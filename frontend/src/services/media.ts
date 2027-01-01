/** Files without a YouTube link have keys starting "~v", "~a", or "~i": video, audio, or image. */
export const isUpload = (key: string) => key.startsWith("~");
export const isImage = (key: string) => key.startsWith("~i");
export const mediaUrl = (key: string) => `/api/v1/media/${encodeURIComponent(key)}`;
