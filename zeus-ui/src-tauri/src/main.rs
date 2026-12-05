#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::Manager;

mod python_sidecar;
mod tray;
mod window;
mod permissions;

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_process::init())
        .setup(|app| {
            let app_handle = app.handle();
            python_sidecar::spawn_python_sidecar(app_handle)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            tray::toggle_tray,
            window::focus_window,
            permissions::request_permission,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
