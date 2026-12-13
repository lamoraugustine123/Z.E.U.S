import { useMemo } from "react";
import { apiRequest } from "../services/api";
import { invoke } from "@tauri-apps/api/core";

export function useZeusApi() {
  const api = useMemo(() => ({
    async sendMessage(message: string, conversationId?: number, provider?: string, model?: string, opts?: { alreadySaved?: boolean; attachments?: any[] }) {
      if (opts?.attachments && opts.attachments.length > 0) {
        return apiRequest(`/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message,
            conversation_id: conversationId ?? null,
            provider: provider ?? null,
            model: model ?? null,
            already_saved: !!opts.alreadySaved,
            attachments: opts.attachments,
          }),
        });
      }
      const params = new URLSearchParams();
      params.set("message", message);
      if (conversationId) params.set("conversation_id", String(conversationId));
      if (provider) params.set("provider", provider);
      if (model) params.set("model", model);
      if (opts?.alreadySaved) params.set("already_saved", "true");
      return apiRequest(`/chat?${params.toString()}`, { method: "POST" });
    },

    async listConversations() {
      return apiRequest("/conversations");
    },

    async getMessages(conversationId: number) {
      return apiRequest(`/conversations/${conversationId}/messages`);
    },

    async createConversation(title?: string) {
      const params = new URLSearchParams();
      if (title) params.set("title", title);
      return apiRequest(`/conversations?${params.toString()}`, { method: "POST" });
    },

    async listPermissions() {
      return apiRequest("/permissions");
    },

    async grantPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/grant`, { method: "POST" });
    },

    async denyPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/deny`, { method: "POST" });
    },

    async checkPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/check`);
    },

    async getMood() {
      return apiRequest("/mood");
    },

    async setMood(mood: string) {
      return apiRequest("/mood", { method: "POST", body: JSON.stringify({ mood }) });
    },

    async executeAutomation(tool: string, params: Record<string, any> = {}) {
      const qs = new URLSearchParams();
      qs.set("tool", tool);
      return apiRequest(`/automation/execute?${qs.toString()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
      });
    },

    async captureContext() {
      return apiRequest("/context/all");
    },

    async captureScreen(monitor?: number) {
      const qs = new URLSearchParams();
      if (monitor !== undefined) qs.set("monitor", String(monitor));
      return apiRequest(`/context/screen?${qs.toString()}`);
    },

    async getActiveWindow() {
      return apiRequest("/context/window");
    },

    async getClipboard() {
      return apiRequest("/context/clipboard");
    },

    async setClipboard(text: string) {
      return apiRequest("/context/clipboard", {
        method: "POST",
        body: JSON.stringify({ text }),
      });
    },

    async getClipboardHistory(limit?: number) {
      const qs = new URLSearchParams();
      if (limit !== undefined) qs.set("limit", String(limit));
      return apiRequest(`/context/clipboard/history?${qs.toString()}`);
    },

    async listModels(provider?: string) {
      const qs = new URLSearchParams();
      if (provider) qs.set("provider", provider);
      return apiRequest(`/models?${qs.toString()}`);
    },

    async getActiveModel() {
      return apiRequest(`/models/active`);
    },
    async setActiveModel(provider?: string | null, model?: string | null) {
      return apiRequest(`/models/active`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: provider ?? null, model: model ?? null }),
      });
    },

    async getSystemStats() {
      return apiRequest("/system/stats");
    },

    async sidecarStatus() {
      return invoke("sidecar_status");
    },

    async sidecarSpawn() {
      return invoke("sidecar_spawn");
    },

    async sidecarStop() {
      return invoke("sidecar_stop");
    },

    async backendHealth() {
      return invoke("backend_health");
    },

    async listImageProviders() {
      return apiRequest(`/images/providers`);
    },

    async getImageStatus() {
      return apiRequest(`/images/status`);
    },

    async generateImage(params: {
      prompt: string;
      provider?: string;
      width?: number;
      height?: number;
      count?: number;
      seed?: number;
      source_image_id?: string;
      site_id?: string;
      approve_external_upload?: boolean;
    }) {
      const qs = new URLSearchParams();
      qs.set("prompt", params.prompt);
      if (params.provider) qs.set("provider", params.provider);
      if (params.width) qs.set("width", String(params.width));
      if (params.height) qs.set("height", String(params.height));
      if (params.count) qs.set("count", String(params.count));
      if (params.seed !== undefined) qs.set("seed", String(params.seed));
      if (params.source_image_id) qs.set("source_image_id", params.source_image_id);
      if (params.site_id) qs.set("site_id", params.site_id);
      if (params.approve_external_upload) qs.set("approve_external_upload", "true");
      return apiRequest(`/images/generate?${qs.toString()}`, { method: "POST" });
    },

    async getImageJob(jobId: string) {
      return apiRequest(`/images/jobs/${jobId}`);
    },

    async cancelImageJob(jobId: string) {
      return apiRequest(`/images/jobs/${jobId}/cancel`, { method: "POST" });
    },

    async listImageLibrary(limit = 50, query?: string) {
      const qs = new URLSearchParams();
      qs.set("limit", String(limit));
      if (query) qs.set("query", query);
      return apiRequest(`/images/library?${qs.toString()}`);
    },

    async deleteImageLibraryItem(imageId: string) {
      return apiRequest(`/images/library/${imageId}?confirm=true`, { method: "DELETE" });
    },

    async addImageProvider(params: {
      name: string;
      website: string;
      kind?: string;
      automation_permitted?: boolean;
    }) {
      const qs = new URLSearchParams();
      qs.set("name", params.name);
      qs.set("website", params.website);
      qs.set("kind", params.kind || "website");
      qs.set("automation_permitted", params.automation_permitted ? "true" : "false");
      return apiRequest(`/images/providers/manual?${qs.toString()}`, { method: "POST" });
    },

    imageFileUrl(imageId: string) {
      return `http://localhost:8765/api/v1/images/library/${imageId}/file`;
    },
  }), []);

  return api;
}
