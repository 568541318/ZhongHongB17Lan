# Contributing

Thanks for helping improve ZhongHong B17 LAN.

## Development

1. Fork and clone the repository.
2. Create a feature branch.
3. Install tooling:

```bash
python3 -m pip install ruff pytest attrs
```

4. Run checks before opening a pull request:

```bash
ruff check .
ruff format --check .
pytest
```

## Code layout

- `custom_components/zhonghong_b17_lan/` — Home Assistant integration
- `custom_components/zhonghong_b17_lan/zhong_hong_b17_hvac/` — TCP protocol driver
- `tests/` — driver and fault-mapping unit tests
- `dashboards/` — Scheme B Sections dashboard template

## Pull requests

- Use Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Describe protocol or UI changes clearly, including any breaking changes.
- Do not commit secrets, live gateway captures with personal network details, or generated `__pycache__` files.

## Fault-code reports

Toshiba OEM fault meanings vary by model. When reporting a code:

1. Record the raw Byte.11 value from diagnostics or the VRF panel.
2. Photograph or note the code shown on the indoor/outdoor unit.
3. Only then propose a mapping such as `0x1A=排水泵异常`.
