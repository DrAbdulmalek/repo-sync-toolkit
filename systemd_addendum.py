
SYSTEMD_USER_DIR = Path.home() / ".config/systemd/user"
SERVICE_NAME = "repo-audit-preview.service"
TIMER_NAME = "repo-audit-preview.timer"


def build_systemd_service(cfg: AppConfig) -> str:
    py = sys.executable
    root = str(cfg.root_dir)
    ctrl = str(Path(__file__).resolve())
    return (
        "[Unit]\n"
        "Description=Audit Git repositories and preview clean sync\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f'ExecStart={py} {ctrl} --root "{root}" --max-mb {cfg.max_mb} --timeout {cfg.timeout} --action audit\n'
        f'ExecStart={py} {ctrl} --root "{root}" --report-json "{cfg.report_json}" --clean-repos-file "{cfg.clean_repos_file}" --action extract-clean\n'
        f'ExecStart={py} {ctrl} --root "{root}" --max-mb {cfg.max_mb} --timeout {cfg.timeout} --report-json "{cfg.report_json}" --clean-repos-file "{cfg.clean_repos_file}" --action dry-run-sync\n'
    )


def build_systemd_timer(interval_hours: int = 6, boot_delay_min: int = 5) -> str:
    return (
        "[Unit]\n"
        "Description=Run Git repository audit and dry-run preview periodically\n\n"
        "[Timer]\n"
        f"OnBootSec={boot_delay_min}m\n"
        f"OnUnitActiveSec={interval_hours}h\n"
        "Persistent=true\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def systemd_enable_preview(cfg: AppConfig, interval_hours: int = 6) -> int:
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)
    service_path = SYSTEMD_USER_DIR / SERVICE_NAME
    timer_path = SYSTEMD_USER_DIR / TIMER_NAME

    service_path.write_text(build_systemd_service(cfg), encoding="utf-8")
    timer_path.write_text(build_systemd_timer(interval_hours=interval_hours), encoding="utf-8")

    for cmd in (
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", TIMER_NAME],
    ):
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            return res.returncode

    print(f"تم إنشاء وتفعيل {TIMER_NAME} (كل {interval_hours} ساعات) في {SYSTEMD_USER_DIR}")
    return 0


def systemd_disable_preview() -> int:
    res = subprocess.run(
        ["systemctl", "--user", "disable", "--now", TIMER_NAME],
        check=False,
    )
    print(f"تم إيقاف وتعطيل {TIMER_NAME} (إن كان مفعلاً).")
    return res.returncode


Python

