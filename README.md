# Syllab234

A collaborative academic resource platform connecting Nigerian students with lecture notes and study materials.

## Course materials

The materials feature uses the existing university, course, and profile records. Apply database changes with:

```bash
alembic upgrade head
```

If courses have not already been imported, populate the course table after importing universities:

```bash
python scripts/seed_courses.py
```

Course imports are idempotent and only add valid, non-conflicting course codes that match an existing university name. Existing courses are not overwritten.

Files are stored privately in the configured S3-compatible bucket. Uploads are limited to 20 MB and supported PDF, Office, text, PNG, and JPEG files. The app creates short-lived signed links for viewing.

### Neon Auth configuration

The backend validates the signed-in user's Neon Auth session through its `get-session` endpoint. Set `NEON_AUTH_BASE_URL` in the local `.env` file and in the deployment's server-side environment/secrets. Do not commit the URL or any credentials.

To obtain the value, open the Neon Console, select the project with Auth enabled, and copy the Auth Base URL from **Settings → Better Auth → Project Info**. It has a form similar to `https://ep-xxx.neonauth.<region>.aws.neon.build/neondb/auth`; use your project's actual URL. The feature intentionally does not invent a URL or fall back to an unverified identity. When the setting is empty, public browsing remains available while uploads, likes, and owner management return an explicit configuration error.

Existing Neon Auth user identities are associated with the app's `Profile` table on first authenticated use. The browser must send its Neon Auth session cookie to this app so the backend can validate it. Configure the auth client/domain accordingly before deployment.
