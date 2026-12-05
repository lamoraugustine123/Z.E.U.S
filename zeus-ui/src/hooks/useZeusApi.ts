import { apiRequest } from "../services/api";

export function useZeusApi() {
  async function sendMessage(message: string, conversationId?: number) {
    const params = new URLSearchParams();
    params.set("message", message);
    if (conversationId) params.set("conversation_id", String(conversationId));
    return apiRequest(`/chat?${params.toString()}`, { method: "POST" });
  }

  async function listConversations() {
    return apiRequest("/conversations");
  }

  async function getMessages(conversationId: number) {
    return apiRequest(`/conversations/${conversationId}/messages`);
  }

  async function createConversation(title?: string) {
    const params = new URLSearchParams();
    if (title) params.set("title", title);
    return apiRequest(`/conversations?${params.toString()}`, { method: "POST" });
  }

  // Permissions
  async function listPermissions() {
    return apiRequest("/permissions");
  }

  async function grantPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/grant`, { method: "POST" });
  }

  async function denyPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/deny`, { method: "POST" });
  }

  async function checkPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/check`);
  }

  // Automation
  async function executeAutomation(tool: string, params: Record<string, any> = {}) {
    const qs = new URLSearchParams();
    qs.set("tool", tool);
    return apiRequest(`/automation/execute?${qs.toString()}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
  }

  return {
    sendMessage,
    listConversations,
    getMessages,
    createConversation,
    listPermissions,
    grantPermission,
    denyPermission,
    checkPermission,
    executeAutomation,
  };
}
