#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::Manager;

mod api_proxy;
mod permissions;
mod python_sidecar;
mod tray;
mod window;

fn main() {
    tauri::Builder::default()
        .manage(python_sidecar::SidecarState::new())
        .setup(|app| {
            let app_handle = app.handle();
            let state: tauri::State<'_, python_sidecar::SidecarState> = app.state();
            state.spawn(&app_handle)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            tray::toggle_tray,
            window::focus_window,
            permissions::request_permission,
            python_sidecar::sidecar_spawn,
            python_sidecar::sidecar_stop,
            python_sidecar::sidecar_status,
            api_proxy::api_proxy,
            api_proxy::backend_health,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
