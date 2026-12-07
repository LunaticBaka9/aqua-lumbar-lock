#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float uTime;
    float uAspect;
};

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void main() {
    vec2 uv = qt_TexCoord0;

    // Diagonal sunbeam coordinates sloping gently down-right
    float rayCoord = (uv.x - 0.18) * 1.15 - uv.y * 0.32;
    float sway = sin(uTime * 0.42) * 0.04;

    float r1 = pow(max(0.0, sin((rayCoord + sway) * 11.0 + uTime * 0.55) * 0.5 + 0.5), 3.2);
    float r2 = pow(max(0.0, sin((rayCoord - sway * 0.7) * 18.0 - uTime * 0.35 + 1.7) * 0.5 + 0.5), 4.0);
    float r3 = noise(vec2(rayCoord * 6.5 + uTime * 0.14, uv.y * 1.4));

    // Fade rays smoothly from top surface downward
    float verticalFade = smoothstep(0.92, 0.0, uv.y);
    float beam = (r1 * 0.52 + r2 * 0.34 + r3 * 0.28) * verticalFade;

    // Top surface caustic shimmer band
    float surfWave = noise(vec2(uv.x * 12.0 + uTime * 0.65, uv.y * 18.0 - uTime * 0.35));
    float surfaceGlow = smoothstep(0.24, 0.0, uv.y) * (0.35 + 0.65 * surfWave);

    // Subtle floating underwater plankton sparkles
    vec2 speckUv = vec2(uv.x * uAspect * 14.0, uv.y * 14.0 - uTime * 0.12);
    vec2 cell = floor(speckUv);
    vec2 local = fract(speckUv) - 0.5;
    float rnd = hash21(cell);
    vec2 jitter = vec2(sin(uTime * 0.7 + rnd * 6.28), cos(uTime * 0.5 + rnd * 6.28)) * 0.25;
    float speck = smoothstep(0.08, 0.01, length(local - jitter)) * step(0.84, rnd) * 0.22;

    // Gentle deep-water peripheral vignette
    vec2 centered = (uv - 0.5) * vec2(1.05, 1.15);
    float vig = smoothstep(0.45, 0.96, length(centered));

    vec3 rayColor = vec3(0.46, 0.88, 1.0) * (beam * 0.24 + surfaceGlow * 0.22 + speck);
    vec3 vigTint = vec3(0.0, 0.04, 0.12);

    float rayAlpha = clamp(beam * 0.22 + surfaceGlow * 0.20 + speck, 0.0, 0.42);
    float vigAlpha = vig * 0.34;
    float outAlpha = clamp(rayAlpha + vigAlpha, 0.0, 0.55);

    vec3 finalRgb = rayColor + vigTint * vigAlpha;
    fragColor = vec4(finalRgb * qt_Opacity, outAlpha * qt_Opacity);
}
