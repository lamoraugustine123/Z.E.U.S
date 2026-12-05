use std::process::{Command, Stdio, Child};
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Emitter, State, Runtime};
use serde::{Deserialize, Serialize};

/// State shared across Tauri commands for the Python sidecar
pub struct SidecarState {
    pub inner: Mutex<Option<Arc<Mutex<SidecarInner>>>>,
}

pub struct SidecarInner {
    pub child: Option<Child>,
    pub restart_count: u32,
    pub max_restarts: u32,
    pub running: bool,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct SidecarStatus {
    pub running: bool,
    pub restart_count: u32,
    pub max_restarts: u32,
}

impl Default for SidecarState {
    fn default() -> Self {
        Self::new()
    }
}

impl SidecarState {
    pub fn new() -> Self {
        Self {
            inner: Mutex::new(None),
        }
    }

    pub fn spawn<R: Runtime>(&self, app: &AppHandle<R>) -> Result<(), Box<dyn std::error::Error>> {
        // Check if already running
        {
            let guard = self.inner.lock().unwrap();
            if let Some(ref arc) = *guard {
                let mut inner = arc.lock().unwrap();
                if inner.running {
                    if let Some(ref mut child) = inner.child {
                        match child.try_wait() {
                            Ok(None) => return Ok(()), // Still running
                            _ => {} // Process exited, continue to respawn
                        }
                    }
                }
            }
        }

        let python_cmd = if cfg!(target_os = "windows") {
            "python"
        } else {
            "python3"
        };

        let mut child = Command::new(python_cmd)
            .arg("-m")
            .arg("zeus.main")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .stdin(Stdio::piped())
            .spawn()?;

        let app_handle = app.clone();
        if let Some(stdout) = child.stdout.take() {
            std::thread::spawn(move || {
                use std::io::{BufRead, BufReader};
                let reader = BufReader::new(stdout);
                for line in reader.lines().flatten() {
                    let _ = app_handle.emit("python:log", serde_json::json!({ "stream": "stdout", "line": line }));
                }
            });
        }

        let app_handle2 = app.clone();
        if let Some(stderr) = child.stderr.take() {
            std::thread::spawn(move || {
                use std::io::{BufRead, BufReader};
                let reader = BufReader::new(stderr);
                for line in reader.lines().flatten() {
                    let _ = app_handle2.emit("python:log", serde_json::json!({ "stream": "stderr", "line": line }));
                }
            });
        }

        let inner = SidecarInner {
            child: Some(child),
            restart_count: 0,
            max_restarts: 5,
            running: true,
        };
        let arc = Arc::new(Mutex::new(inner));
        let arc_clone = arc.clone();

        *self.inner.lock().unwrap() = Some(arc);

        // Start monitor thread
        let app_handle3 = app.clone();
        std::thread::spawn(move || {
            Self::monitor_loop(app_handle3, arc_clone);
        });

        Ok(())
    }

    fn monitor_loop<R: Runtime>(app: AppHandle<R>, inner: Arc<Mutex<SidecarInner>>) {
        loop {
            let (should_continue, exit_code, restart_count, max_restarts, should_restart) = {
                let mut guard = inner.lock().unwrap();
                if !guard.running {
                    break;
                }
                match guard.child.as_mut() {
                    Some(child) => match child.try_wait() {
                        Ok(None) => {
                            // Still running
                            drop(guard);
                            std::thread::sleep(std::time::Duration::from_secs(1));
                            continue;
                        }
                        Ok(Some(status)) => {
                            let code = status.code();
                            let rc = guard.restart_count;
                            let mr = guard.max_restarts;
                            let should = guard.running && rc < mr;
                            (true, code, rc, mr, should)
                        }
                        Err(_) => {
                            break;
                        }
                    }
                    None => break,
                }
            };

            if !should_continue {
                break;
            }

            if let Some(code) = exit_code {
                if should_restart {
                    let _ = app.emit("python:restart", serde_json::json!({
                        "count": restart_count + 1,
                        "max": max_restarts,
                        "exit_code": code,
                    }));
                    std::thread::sleep(std::time::Duration::from_secs(2));
                    if let Err(e) = Self::respawn(&app, &inner) {
                        let _ = app.emit("python:error", serde_json::json!({
                            "message": e.to_string(),
                        }));
                        break;
                    }
                } else {
                    let mut g = inner.lock().unwrap();
                    g.running = false;
                    let _ = app.emit("python:stopped", serde_json::json!({}));
                    break;
                }
            }
        }
    }

    fn respawn<R: Runtime>(app: &AppHandle<R>, inner: &Arc<Mutex<SidecarInner>>) -> Result<(), Box<dyn std::error::Error>> {
        let python_cmd = if cfg!(target_os = "windows") { "python" } else { "python3" };
        let mut child = Command::new(python_cmd)
            .arg("-m")
            .arg("zeus.main")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .stdin(Stdio::piped())
            .spawn()?;

        let app_handle = app.clone();
        if let Some(stdout) = child.stdout.take() {
            std::thread::spawn(move || {
                use std::io::{BufRead, BufReader};
                let reader = BufReader::new(stdout);
                for line in reader.lines().flatten() {
                    let _ = app_handle.emit("python:log", serde_json::json!({ "stream": "stdout", "line": line }));
                }
            });
        }
        let app_handle2 = app.clone();
        if let Some(stderr) = child.stderr.take() {
            std::thread::spawn(move || {
                use std::io::{BufRead, BufReader};
                let reader = BufReader::new(stderr);
                for line in reader.lines().flatten() {
                    let _ = app_handle2.emit("python:log", serde_json::json!({ "stream": "stderr", "line": line }));
                }
            });
        }

        let mut guard = inner.lock().unwrap();
        if let Some(ref mut old_child) = guard.child {
            let _ = old_child.kill();
        }
        guard.child = Some(child);
        guard.restart_count += 1;
        guard.running = true;
        Ok(())
    }

    pub fn stop(&self) -> Result<(), Box<dyn std::error::Error>> {
        let guard = self.inner.lock().unwrap();
        if let Some(ref arc) = *guard {
            let mut inner = arc.lock().unwrap();
            inner.running = false;
            if let Some(ref mut child) = inner.child {
                let _ = child.kill();
            }
        }
        Ok(())
    }

    pub fn status(&self) -> SidecarStatus {
        let guard = self.inner.lock().unwrap();
        match guard.as_ref() {
            Some(arc) => {
                let inner = arc.lock().unwrap();
                SidecarStatus {
                    running: inner.running,
                    restart_count: inner.restart_count,
                    max_restarts: inner.max_restarts,
                }
            }
            None => SidecarStatus {
                running: false,
                restart_count: 0,
                max_restarts: 5,
            },
        }
    }
}

// Tauri commands

#[tauri::command]
pub fn sidecar_spawn<R: Runtime>(state: State<'_, SidecarState>, app: AppHandle<R>) -> Result<SidecarStatus, String> {
    state.spawn(&app).map_err(|e| e.to_string())?;
    Ok(state.status())
}

#[tauri::command]
pub fn sidecar_stop(state: State<'_, SidecarState>) -> Result<SidecarStatus, String> {
    state.stop().map_err(|e| e.to_string())?;
    Ok(state.status())
}

#[tauri::command]
pub fn sidecar_status(state: State<'_, SidecarState>) -> SidecarStatus {
    state.status()
}
