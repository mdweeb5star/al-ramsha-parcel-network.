import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "ly.alramsha.network",
  appName: "Al-Ramsha Parcel Network",
  webDir: "dist",
  android: {
    allowMixedContent: false,
  },
};

export default config;
