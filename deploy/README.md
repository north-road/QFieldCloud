# QFieldCloud deploy

Scripts for deploying this fork of QFieldCloud to a single Azure VM with docker compose.

| File | Purpose |
|------|---------|
| `cloud-init.yaml.example` | Template for the VM's custom data. Copy to `cloud-init.yaml` (git-ignored) and edit. |
| `qfc-bootstrap.sh` | Idempotent deploy script: updates code, writes `.env`, gets TLS cert, builds, starts. |
| `qfieldcloud.service` | systemd unit that runs `docker compose up -d` at boot. Installed by the bootstrap. |

## Settings

Four values go in `cloud-init.yaml`, which cloud-init writes to `/etc/qfc-deploy.conf` on the VM:

| Key | Meaning |
|-----|---------|
| `QFC_REPO` | URL of this fork |
| `QFC_REF` | Branch or tag to deploy (default `deploy`) |
| `QFC_HOST` | Public hostname (must match the VM's DNS label) |
| `LETSENCRYPT_EMAIL` | Contact email for Let's Encrypt |

### Script parameters and assumptions
- `QFC_REPO` is the **origin** repo URL in all scripts
- `QFC_REPO` is a `git clone`. The **upstream** repo URL is the parent project: `https://github.com/opengisch/QFieldCloud`
- Git fetch / merge uses the **upstream** `release` branch (not `main`)
- Git checkout / pull uses the `QFC_REF` (default value `deploy`) branch or tag of the **origin** repo (not 'main`)

## Initial deploy

0. Make sure the `deploy/` files are committed and pushed on the branch named by `QFC_REF`.

### Deploy from existing Azure VM

1. Local checkout (full)

   ```bash
   git clone --recurse-submodules https://github.com/<you>/QFieldCloud
   cd QFieldCloud
   git checkout deploy        # not "main"
   git remote add upstream https://github.com/opengisch/QFieldCloud
   ```

2. Create cloud-init launch file:

   ```bash
   cp deploy/cloud-init.yaml.example deploy/cloud-init.yaml
   # edit QFC_REPO, QFC_REF, QFC_HOST, LETSENCRYPT_EMAIL
   ```

### Deploy from Azure "Ephemeral Shell"

1. Local checkout (minimal)

   ```bash
   git clone --branch deploy https://github.com/<you>/QFieldCloud && cd QFieldCloud

2. Create cloud-init launch file:

   ```bash
   # edit "< >" items before running
   git clone --branch deploy https://github.com/<you>/QFieldCloud && cd QFieldCloud
   sed \
   -e 's|YOUR_CLONE_REPO_URL|https://github.com/<you>/QFieldCloud|' \
   -e 's|YOUR_BRANCH|deploy|' \
   -e 's|YOUR_HOST_LABEL|<your-azure-dns-prefix>|' \
   -e 's|you@example.com|<you@yourco.com>|' \
   deploy/cloud-init.yaml.example > deploy/cloud-init.yaml
   ```

### Both

3. Create the VM with cloud-init.yaml custom data, and open ports 80 and 443 in the NSG:

   ```bash
   az vm create ... --custom-data deploy/cloud-init.yaml ...
   ```

4. Connect and watch progress on the VM: `sudo tail -f /var/log/cloud-init-output.log`

5. When it reports `UP`, follow the instructions from https://github.com/opengisch/QFieldCloud#launch-a-local-instance

   ```bash
   cd /opt/QFieldCloud
   docker compose exec app python manage.py migrate
   docker compose exec app python manage.py collectstatic --noinput
   docker compose exec app python manage.py createsuperuser --username super_user --email super@user.com
   ```

If the bootstrap fails (usually DNS or NSG), fix the cause and re-run it (see below).

## Subsequent deploys

On the VM:

```bash
sudo bash /opt/QFieldCloud/deploy/qfc-bootstrap.sh            # follow QFC_REF
sudo bash /opt/QFieldCloud/deploy/qfc-bootstrap.sh v0.31.0    # or pin a branch/tag for this run
```

The script fetches, checks out the ref, rebuilds, and recreates any container whose image or environment changed. Secrets in `.env` are generated once and never regenerated. `SENTRY_RELEASE` is refreshed from `git describe` on every run.

## Merge upstream

On your dev machine:

```bash
git fetch upstream --tags
git checkout deploy
git merge upstream/release
git push origin deploy --tags
```

Then run a subsequent deploy on the VM.

## Useful commands (on the VM, in `/opt/QFieldCloud`)

```bash
docker compose ps                  # container status
docker compose logs -f app nginx   # logs
sudo systemctl stop qfieldcloud    # stop everything (e.g. to save cost)
sudo systemctl start qfieldcloud   # start again
```

## Notes

- `deploy/cloud-init.yaml` is git-ignored. Only the `.example` is committed.
- The version string shown in the site header comes from `SENTRY_RELEASE` in `.env`.
- Custom data is stored with the VM in Azure. Don't put tokens in it.
