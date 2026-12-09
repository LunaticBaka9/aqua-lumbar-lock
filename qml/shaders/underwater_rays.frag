#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float uTime;
    float uAspect;
    float uSpanOffset;
    float uSpanScale;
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
    // Map local screen UV.x into global panoramic virtual-desktop [0, 1] space
    float spanScale = max(uSpanScale, 0.01);
    float aspectScale = max(uAspect / 1.6, 0.5);
    vec2 uv = vec2(uSpanOffset + qt_TexCoord0.x * spanScale, qt_TexCoord0.y);

    // Continuous diagonal volumetric sunlight shafts across single or multiple displays
    float rayCoord = (uv.x - 0.16) * (1.15 * aspectScale) - uv.y * 0.30;
    float sway = sin(uTime * 0.38) * 0.035;

    float r1 = pow(max(0.0, sin((rayCoord + sway) * 10.5 + uTime * 0.48) * 0.5 + 0.5), 3.6);
    float r2 = pow(max(0.0, sin((rayCoord - sway * 0.7) * 17.0 - uTime * 0.30 + 1.7) * 0.5 + 0.5), 4.4);
    float r3 = noise(vec2(rayCoord * 6.0 + uTime * 0.12, uv.y * 1.4));

    // Concentrate translucent sunlight shafts in the upper 62% of open water
    float verticalFade = smoothstep(0.62, 0.0, uv.y);
    float beam = (r1 * 0.52 + r2 * 0.30 + r3 * 0.20) * verticalFade;

    // Gentle sunlit water-surface shimmer along the upper edge
    float surfWave = noise(vec2(uv.x * (11.0 * aspectScale) + uTime * 0.58, uv.y * 16.0 - uTime * 0.30));
    float surfaceGlow = smoothstep(0.20, 0.0, uv.y) * (0.28 + 0.72 * surfWave);

    // Restrained lower-edge vignette so upper water stays luminous and airy
    vec2 centered = (uv - 0.5) * vec2(1.02, 1.08);
    float vig = smoothstep(0.56, 1.04, length(centered)) * (0.25 + 0.75 * uv.y);

    vec3 rayColor = vec3(0.46, 0.84, 1.00) * (beam * 0.13 + surfaceGlow * 0.12);
    vec3 vigTint = vec3(0.01, 0.05, 0.09);

    float rayAlpha = clamp(beam * 0.11 + surfaceGlow * 0.10, 0.0, 0.19);
    float vigAlpha = vig * 0.16;
    float outAlpha = clamp(rayAlpha + vigAlpha, 0.0, 0.30);

    vec3 finalRgb = rayColor + vigTint * vigAlpha;
    fragColor = vec4(finalRgb * qt_Opacity, outAlpha * qt_Opacity);
}
