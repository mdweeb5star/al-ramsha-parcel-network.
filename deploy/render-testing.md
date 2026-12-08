# Render free test deployment

This is a disposable test environment only. Render free web services can sleep and have ephemeral filesystems; the free PostgreSQL database expires after 30 days. Keep real customer, parcel, media, and finance data off this environment. See [Render's free service limits](https://render.com/docs/free).

## Create the Render services

1. In Render, choose **New → Blueprint** and connect the private GitHub repository `mdweeb5star/al-ramsha-parcel-network` on branch `main`.
2. Select `render.yaml` as the Blueprint file and review the plan before applying it. It creates a free API service, free static client, and free PostgreSQL 16 database in Frankfurt. Do not upgrade any service to a paid plan for this test deployment.
3. Wait for all three services to finish deploying. The API start command applies Alembic migrations and seeds Tripoli zones T01–T08 before starting FastAPI.
4. Open the static site named `alramsha-mdweeb5star-test-web`. If Render reports that one of the service names or `onrender.com` hostnames is already taken, change the unique suffix in `render.yaml` and update both `CORS_ALLOWED_ORIGINS` and `VITE_API_BASE_URL` to match, then push the change and sync the Blueprint.
5. Open the static site's `onrender.com` URL. The first API request may wait while the free API service wakes.

The free API has no persistent disk. Uploaded test media disappears after a restart or spin-down. The API is configured with a temporary `/tmp` media directory for this reason.

## Create the first test administrator

Render free web services do not provide dashboard shell or SSH access, so create the first user from the project on your Windows computer using the database's **External Database URL**. Do not paste that URL into chat or commit it. From PowerShell in the project folder, run this block; it masks the URL as you type and the CLI masks the new password:

```powershell
$secureDbUrl = Read-Host 'Paste Render External Database URL' -AsSecureString
$urlPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureDbUrl)
try {
    $env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($urlPointer)
    .\.venv\Scripts\python.exe -m app.cli bootstrap-admin
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($urlPointer)
    Remove-Variable secureDbUrl, urlPointer -ErrorAction SilentlyContinue
}
```

Use a new test password, not a production or email password. After the command confirms the administrator was created, sign in at the Render static-site URL. Use Render's service logs and `/api/v1/health/ready` to diagnose startup errors.

## Future code changes

The Render Blueprint is stored in [`render.yaml`](../render.yaml). After making deployment changes locally, review the diff, commit, and push to `main`; Render will redeploy from GitHub. Never commit `.env`, `.env.production`, database URLs, or passwords.
