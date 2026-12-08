import { test, expect } from '@playwright/test';

test.describe('Surakshit Basti End-to-End Verification', () => {
  test('1-4. Dashboard loads, Risk Map renders, Real GIS & Demo Solver modes stay separated', async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });

    await page.goto('/');
    await expect(page.getByText('Surakshit Basti')).toBeVisible();
    await expect(page.getByText('PostGIS Active')).toBeVisible();

    // Risk Map canvas renders
    await expect(page.locator('canvas.maplibregl-canvas')).toBeVisible();

    // Real OSM + GIS Mode active by default and never mixes synthetic labels
    await expect(page.getByText(/REAL WAYANAD DATA \(\d+ OSM Settlements, \d+ GIS-Screened Candidates/i)).toBeVisible();
    await expect(page.getByText(/field-verified \/ 8 GIS-screened/i)).toBeVisible();

    // Switch to Demo Solver Mode and back to Real OSM + GIS Mode
    await page.getByRole('button', { name: 'Demo Solver Mode' }).click();
    await expect(page.getByText(/DEMO SOLVER MODE \(10 DEMO_SYNTHETIC Habitations/i)).toBeVisible();

    await page.getByRole('button', { name: 'Real OSM + GIS Mode' }).click();
    await expect(page.getByText(/REAL WAYANAD DATA/i)).toBeVisible();

    expect(consoleErrors.filter((e) => !e.includes('tile.openstreetmap.org'))).toEqual([]);
  });

  test('5-7 & 9. Navigation across Overview, Priority Habitations, Capacity, Simulator, Alerts, and Data & Sources', async ({ page }) => {
    test.setTimeout(60_000);
    await page.goto('/');
    await expect(page.getByText('PostGIS Active')).toBeVisible();

    // Overview page + Real-Data Assessment summary
    await page.getByRole('button', { name: 'Overview' }).click();
    await expect(page.getByText(/District Operational Summary/i)).toBeVisible();
    await expect(page.getByText(/Real-Data Assessment \(\d+ OSM Settlements\)/i)).toBeVisible();

    // Priority Habitations page + Detail Drawer
    await page.getByRole('button', { name: 'Priority Habitations' }).click();
    await expect(page.getByText('Meppadi', { exact: true })).toBeVisible();
    await page.getByText('Meppadi', { exact: true }).click();
    await expect(page.getByText(/Risk Rating \(0–100\)/i)).toBeVisible();
    await expect(page.getByText(/XAI Relocation Rationale/i)).toBeVisible();
    await page.getByRole('button', { name: 'Close drawer' }).click();

    // Capacity page + Site Detail Drawer
    await page.getByRole('button', { name: 'Capacity' }).click();
    await expect(page.getByText(/Relocation & Carrying Capacity Matrix/i)).toBeVisible();
    await page.getByText(/Kalpetta Town Ground/i).first().click();
    await expect(page.getByText(/Resource-Wise Carrying Capacity/i)).toBeVisible();
    await page.getByRole('button', { name: 'Close site drawer' }).click();

    // Simulator page: run a real 1.2x scenario against backend and compare with baseline
    await page.getByRole('button', { name: 'Simulator' }).click();
    await expect(page.getByText(/Baseline vs\. Scenario Comparison/i)).toBeVisible();
    await page.getByRole('button', { name: '+20%' }).click();
    await expect(page.getByText(/Optimization Completed/i)).toBeVisible({ timeout: 25_000 });
    await expect(page.getByText(/Assignment Shifts/i)).toBeVisible();

    // Reset back to 1.0x Baseline
    await page.getByRole('button', { name: '1.0x Base', exact: true }).click();
    await expect(page.getByText(/1\.0x/i).first()).toBeVisible({ timeout: 25_000 });

    // Alerts page
    await page.getByRole('button', { name: 'Alerts' }).click();
    await expect(page.getByText(/Meppadi Chooralmala Debris Flow/i)).toBeVisible();

    // Data & Sources page
    await page.getByRole('button', { name: 'Data & Sources' }).click();
    await expect(page.getByText(/Copernicus DEM GLO-30/i)).toBeVisible();
    await expect(page.getByText(/ESA WorldCover 2021 v200/i)).toBeVisible();
    await expect(page.getByText(/NASA GPM IMERG/i)).toBeVisible();
  });

  test('8. Graceful handling when backend API returns an error', async ({ page }) => {
    await page.route('**/api/v1/status', (route) => route.abort('failed'));
    await page.goto('/');
    await expect(page.getByText('Surakshit Basti')).toBeVisible();
    // Connection pill stays in Connecting state rather than crashing React
    await expect(page.getByText('Connecting')).toBeVisible();
  });
});
