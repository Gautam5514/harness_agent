import "server-only";

import QRCode from "qrcode";

/** An SVG QR code, made on the server (no client JavaScript), for links to Telegram. */
export function qrSvg(text: string) {
  return QRCode.toString(text, { type: "svg", margin: 1, errorCorrectionLevel: "M",
    color: { dark: "#0f172a", light: "#ffffff" } });
}
