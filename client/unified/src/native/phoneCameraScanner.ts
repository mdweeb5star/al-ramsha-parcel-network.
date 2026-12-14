import { Capacitor, registerPlugin } from "@capacitor/core";

type PhoneCameraScanResult = { value: string; format: number };
type PhoneCameraScannerPlugin = {
  scan(options: { qrOnly: boolean }): Promise<PhoneCameraScanResult>;
};

const PhoneCameraScanner = registerPlugin<PhoneCameraScannerPlugin>("PhoneCameraScanner");

export function supportsPhoneCameraScanner(): boolean {
  return Capacitor.isNativePlatform() && Capacitor.getPlatform() === "android";
}

export async function scanWithPhoneCamera(
  qrOnly = false,
): Promise<PhoneCameraScanResult | null> {
  if (!supportsPhoneCameraScanner()) throw new Error("phone_camera_scanner_unavailable");
  try {
    const result = await PhoneCameraScanner.scan({ qrOnly });
    return result.value.trim() ? result : null;
  } catch (error) {
    if (error instanceof Error && error.message.includes("scan_cancelled")) return null;
    throw error;
  }
}
