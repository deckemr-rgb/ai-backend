import { expect, test } from "@playwright/test";
import { appendFileSync, readFileSync } from "node:fs";

const seed = readFileSync(new URL("../../BE-MEDVOICE/cmd/seed/main.go", import.meta.url), "utf8");
const credentials = { username: "budi@rs-saya.example", password: process.env.MEDVOICE_DEMO_PASSWORD || seed.match(/passDoctor\s*=\s*"([^"]+)"/)?.[1] };

async function signIn(page) {
  await page.goto("/ui/");
  await page.getByLabel("Email atau NIP").fill(credentials.username);
  await page.getByLabel("Kata sandi", { exact: true }).fill(credentials.password);
  await page.getByRole("button", { name: "Masuk", exact: true }).click();
  await page.getByRole("button", { name: "Sesi Manual" }).first().waitFor({ timeout: 30_000 });
}

async function startRecording(page, manual) {
  await signIn(page);
  if (manual) {
    await page.getByRole("button", { name: "Sesi Manual" }).first().click();
    await page.getByLabel("No. rawat").fill(manual);
  } else {
    const caseRow = page.locator("tr").filter({ hasText: "Ahmad Fauzi (fiktif)" });
    await caseRow.getByRole("button", { name: "Mulai Sesi" }).click();
  }
  await page.getByRole("checkbox", { name: /Pasien\/wali sudah dijelaskan/ }).check();
  await page.getByRole("button", { name: "Setuju & Mulai Rekam" }).click();
  await expect(page.getByTestId("timer")).toBeVisible({ timeout: 35_000 });
}

async function stopRecording(page) {
  await page.getByTestId("stop").click();
  // Waktu tunggu yang dilihat dokter: klik konfirmasi Selesai sampai layar review tampil.
  const started = Date.now();
  await page.getByTestId("stop-confirm").click();
  await expect(page.getByRole("tab", { name: "SOAP", exact: true })).toBeVisible({ timeout: 390_000 });
  const seconds = (Date.now() - started) / 1000;
  console.log(`WAKTU_SELESAI_KE_REVIEW_DETIK=${seconds.toFixed(1)}`);
  if (process.env.MEDVOICE_TIMING_FILE) {
    const row = { seconds, audio: process.env.MEDVOICE_FAKE_MIC_WAV, at: new Date().toISOString() };
    appendFileSync(process.env.MEDVOICE_TIMING_FILE, `${JSON.stringify(row)}\n`);
  }
}

async function finishReview(page) {
  await page.getByRole("tab", { name: "SOAP", exact: true }).click();
  const line = page.locator("textarea").first();
  await line.fill("Catatan dokter untuk sesi uji fiktif.");
  await page.getByRole("checkbox", { name: "Saya telah meninjau SOAP dan kode di atas" }).check();
  await page.getByTestId("approve").click();
  await page.getByTestId("approve-confirm").click();
  await expect(page.getByRole("heading", { name: "Rekam medis terkirim ke SIMRS" })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Lihat catatan" }).click();
  await page.getByRole("tab", { name: "Jejak Sesi" }).click();
  await expect(page.getByText("SOAP diedit", { exact: true }).first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("SOAP disetujui", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("SOAP dikirim ke SIMRS", { exact: true }).first()).toBeVisible();
}

test("rekam sesi fiktif, tinjau bukti, edit SOAP dan kirim ke SIMRS mock", async ({ page }) => {
  await startRecording(page, process.env.MEDVOICE_FIXTURE_NO_RAWAT);
  await expect(page.locator(".chat .tail").filter({ hasText: /\S/ }).first()).toBeVisible({ timeout: 35_000 });
  await expect(page.locator(".chat .txt:not(.live-txt)").filter({ hasText: /\S/ }).first()).toBeVisible({ timeout: 35_000 });
  const seconds = Number(process.env.MEDVOICE_RECORD_SECONDS || "20");
  if (!Number.isInteger(seconds) || seconds < 3 || seconds > 300) throw new Error("Durasi uji harus 3 sampai 300 detik");
  await expect.poll(async () => {
    const [minutes, elapsed] = (await page.getByTestId("timer").innerText()).trim().split(":").map(Number);
    return minutes * 60 + elapsed;
  }, { timeout: (seconds + 5) * 1000 }).toBeGreaterThanOrEqual(seconds);
  await stopRecording(page);
  await expect(page.getByText(/Draft AI.+perlu review/)).toBeVisible();
  await page.getByRole("tab", { name: /Info Klinis/ }).click();
  await page.locator(".pane .list .it:not(.rej)").first().click();
  await expect(page.locator(".hlrow").first()).toBeVisible();
  await page.getByRole("tab", { name: "Transkrip", exact: true }).click();
  await expect(page.getByText("Terlewat", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: /Kode Terminologi/ }).click();
  await expect(page.getByText(/FAKE-(ICD10|ICD9CM|KFA|LOINC)-/).first()).toBeVisible();
  await finishReview(page);
});

test("tinjau dan kirim draf nyata dari rekaman fiktif sebelumnya", async ({ page }) => {
  const session = process.env.MEDVOICE_REVIEW_CASE_ID;
  test.skip(!session, "Uji membutuhkan ID sesi fiktif yang sudah review");
  if (!/^[0-9a-f-]{36}$/.test(session)) throw new Error("ID sesi review tidak sah");
  await signIn(page);
  await page.goto(`/ui/#/session/${session}`);
  await expect(page.getByText(/Draft AI.+perlu review/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/FIKTIF-E2E/).first()).toBeVisible();
  await page.getByRole("tab", { name: /Info Klinis/ }).click();
  await page.locator(".pane .list .it:not(.rej)").first().click();
  await expect(page.locator(".hlrow").first()).toBeVisible();
  await finishReview(page);
});

test("putusnya kanal pratinjau tidak menghentikan rekaman fiktif", async ({ page }) => {
  await page.routeWebSocket(/\/v1\/sessions\/[^/]+\/live\/ws$/, route => {
    route.onMessage(() => {
      route.send('{"t":"error","code":"stt_unavailable"}');
      route.close({ code: 4503 });
    });
  });
  await startRecording(page, "FIKTIF-PREVIEW");
  await expect(page.getByTestId("stt-chip")).toContainText(/tidak (aktif|tersedia)/i);
  await expect(page.getByText("MEREKAM", { exact: true })).toBeVisible();
  await expect.poll(async () => {
    const [minutes, elapsed] = (await page.getByTestId("timer").innerText()).trim().split(":").map(Number);
    return minutes * 60 + elapsed;
  }, { timeout: 25_000 }).toBeGreaterThanOrEqual(10);
  await stopRecording(page);
  await expect(page.getByText(/Draft AI.+perlu review/)).toBeVisible();
  await page.getByRole("tab", { name: "Transkrip", exact: true }).click();
  await expect(page.locator("[id^=seg]").first()).toBeVisible();
});

test("kode prosedur bersumber dari katalog dan dapat ditinjau setelah audio dokter diproses", async ({ page, request }) => {
  const audio = process.env.MEDVOICE_PLATELET_FIXTURE;
  test.skip(!audio, "Membutuhkan audio dokter fiktif yang menyatakan transfusi trombosit sudah dilakukan");
  await signIn(page);
  const login = await request.post("/v1/auth/login", { data: credentials });
  expect(login.ok()).toBeTruthy();
  const headers = { Authorization: "Bearer " + (await login.json()).data.access_token };
  const created = await request.post("/v1/sessions", { headers, data: {
    no_rawat: "FIKTIF-V2-" + Date.now(), consent: { given: true, recorded_by: "Simulasi sintetis" },
  } });
  expect(created.ok()).toBeTruthy();
  const id = (await created.json()).data.id;
  const path = "/v1/sessions/" + id;
  const upload = await request.post(path + "/audio", { headers, multipart: {
    dokter: { name: "simulasi.wav", mimeType: "audio/wav", buffer: readFileSync(audio) },
  } });
  expect(upload.ok()).toBeTruthy();
  expect((await request.post(path + "/finish", { headers })).ok()).toBeTruthy();
  const state = async () => (await (await request.get(path, { headers })).json()).data.status;
  await expect.poll(state, { timeout: 320000, intervals: [1000, 3000] }).not.toBe("processing");
  expect(await state()).toBe("review");
  await page.goto("/ui/#/session/" + id);
  await page.getByRole("tab", { name: /Kode Terminologi/ }).click();
  const card = page.locator("article.cd").filter({ has: page.getByText("99.05", { exact: true }) });
  await expect(card.getByText(/Terisi otomatis/)).toBeVisible();
  await card.getByText("Sumber kode").click();
  await expect(card.getByRole("link", { name: "CMS ICD-9-CM v28" })).toBeVisible();
  await card.getByRole("button", { name: "Ganti" }).click();
  await expect(card.getByRole("button", { name: "Kosongkan kode ini" })).toBeVisible();
  if (process.env.MEDVOICE_TEST_LOCAL_SUBMIT === "1") await finishReview(page);
  console.log("SESI_SIMULASI=" + id);
});
