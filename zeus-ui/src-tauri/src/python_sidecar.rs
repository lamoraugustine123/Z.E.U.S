use std::process::{Command, Stdio};
use tauri::{AppHandle, Manager};

pub fn spawn_python_sidecar(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let python_cmd = if cfg!(target_os = "windows") { "python" } else { "python3" };
    let mut child = Command::new(python_cmd)
        .arg("-m")
        .arg("zeus.main")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;

    let app_handle = app.clone();
    std::thread::spawn(move || {
        if let Some(stdout) = child.stdout.take() {
            use std::io::{BufRead, BufReader};
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                tracing::info!("[python] {}", line);
                let _ = app_handle.emit("python:log", serde_json::json!({ "line": line }));
            }
        }
    });

    Ok(())
}
