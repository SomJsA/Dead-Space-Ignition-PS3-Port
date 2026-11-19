# Interactive 4K window modes — 2026-11-08

The staged HardwareCrack SPU candidate keeps the internal render target at 3840x2160 when `D3D12_IGNITION_SCALE=3`. The previous manual launcher created the OS window from the guest 1280x720 dimensions, so a native 4K render still appeared in a 720p-sized window.

`tools/ps3recomp/libs/video/rsx_d3d12_backend.c` now accepts `D3D12_WINDOW_WIDTH` and `D3D12_WINDOW_HEIGHT` for the client size and logs both the internal render size and the requested window size. `D3D12_WINDOW_MODE` accepts:

- `windowed`: normal resizable window.
- `borderless`: monitor-sized borderless window.
- `exclusive`: DXGI exclusive fullscreen through `SetFullscreenState(TRUE, NULL)`; tearing is disabled for this path and shutdown restores windowed state.

The candidate launcher is `scripts/start-interactive-spu-candidate-20261108.ps1`:

```powershell
# 4K borderless (default)
& .\scripts\start-interactive-spu-candidate-20261108.ps1

# 1920x1080 window while keeping internal 4K rendering
& .\scripts\start-interactive-spu-candidate-20261108.ps1 -WindowMode windowed -WindowWidth 1920 -WindowHeight 1080

# DXGI exclusive fullscreen
& .\scripts\start-interactive-spu-candidate-20261108.ps1 -WindowMode exclusive -WindowWidth 3840 -WindowHeight 2160
```

This is still a performance preview. It does not switch the formal entry point, does not change audio scope, and does not constitute the three-game real-play acceptance.
