export interface AttachmentPayload {
  name: string;
  type: string;
  size: number;
  kind: "text" | "image" | "file";
  text?: string;
  dataUrl?: string;
}

export interface AttachmentMeta {
  name: string;
  type: string;
  size: number;
  kind: "text" | "image" | "file";
  previewUrl?: string;
}
