import { defineConfig } from "@playwright/test";
import base from "./playwright.fretes.config";

export default defineConfig({ ...base, testDir: "./tests/retirada", timeout: 360000, expect: { timeout: 30000 }, use: { ...base.use, trace: "off", actionTimeout: 45000, navigationTimeout: 60000 } });
