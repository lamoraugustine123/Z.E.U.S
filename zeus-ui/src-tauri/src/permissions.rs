#[tauri::command]
pub fn request_permission(capability: String) -> bool {
    // Placeholder: Tauri side delegates capability grants to the Python backend.
    // The Python PermissionManager owns the source of truth.
    tracing::info!("permission requested: {}", capability);
    true
}
