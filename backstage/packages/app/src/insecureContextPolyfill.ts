/*
 * Polyfill crypto.randomUUID cho origin không phải secure context.
 *
 * Trên EC2 lab, Backstage chạy HTTP thuần trên một Elastic IP (http://<ip>:7007). Trình duyệt
 * chỉ cung cấp crypto.randomUUID trong secure context (HTTPS hoặc localhost), nên client
 * signals của Backstage ném `TypeError: globalThis.crypto.randomUUID is not a function` ngay
 * sau khi đăng nhập và cả app thành trang trắng (lab 2026-12-07). CI e2e chạy trên localhost
 * nên không gặp; e2e giờ gỡ API này trước khi app tải để giả lập.
 *
 * crypto.getRandomValues vẫn có trong mọi context, nên UUID v4 sinh ra vẫn dùng CSPRNG.
 * File này phải được import trước './App'. Khi Backstage chạy sau HTTPS thì đoạn này không làm gì.
 */
const webCrypto = globalThis.crypto;

if (
  webCrypto &&
  typeof webCrypto.randomUUID !== 'function' &&
  typeof webCrypto.getRandomValues === 'function'
) {
  const toHex = (byte: number) => byte.toString(16).padStart(2, '0');

  Object.defineProperty(webCrypto, 'randomUUID', {
    configurable: true,
    writable: true,
    value: (): string => {
      const bytes = webCrypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] % 16) + 64; // version 4
      bytes[8] = (bytes[8] % 64) + 128; // variant RFC 4122
      const hex = Array.from(bytes, byte => toHex(byte)).join('');
      return [
        hex.slice(0, 8),
        hex.slice(8, 12),
        hex.slice(12, 16),
        hex.slice(16, 20),
        hex.slice(20),
      ].join('-');
    },
  });
}

export {};
