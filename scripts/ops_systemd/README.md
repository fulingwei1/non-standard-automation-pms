# systemd 定时备份 / 恢复演练

```bash
sudo mkdir -p /var/backups/pms /var/log/pms
sudo cp scripts/ops_systemd/pms-db-backup.service /etc/systemd/system/
sudo cp scripts/ops_systemd/pms-db-backup.timer /etc/systemd/system/
sudo cp scripts/ops_systemd/pms-restore-drill.service /etc/systemd/system/
sudo cp scripts/ops_systemd/pms-restore-drill.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pms-db-backup.timer
sudo systemctl enable --now pms-restore-drill.timer
systemctl list-timers 'pms-*'
```

环境变量放在 `/etc/pms/pms.env`（含 `DATABASE_URL` / `SECRET_KEY` 等）。
