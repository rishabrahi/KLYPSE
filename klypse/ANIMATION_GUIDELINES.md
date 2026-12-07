# Animation guidelines

The dock highlight uses a spring with a stiffness of 420 and damping of 36. Route content arrives over 230 ms with a 6 px translation. Buttons use short 180 ms transitions. Dialogs combine a small scale change with a brief opacity transition.

Use transform and opacity for routine transitions. Keep the dock stable while route content changes. Keyboard focus and opening or closing state should remain understandable during animation.

The landing centerpiece uses lazy Three.js rendering, with a still composition where 3D is unavailable or reduced motion is requested. Pause offscreen motion. Respect the operating-system preference and the studio's additional reduced-motion toggle.
