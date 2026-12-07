float causticPattern(vec2 uv, float t)
{
    vec2 p1 = uv * 0.022 + vec2(t * 0.18, -t * 0.12);
    vec2 p2 = uv * 0.031 + vec2(-t * 0.14, t * 0.21);

    float w1 = sin(p1.x * 3.1 + sin(p1.y * 2.7 + t * 0.8));
    float w2 = cos(p2.y * 3.4 + cos(p2.x * 2.9 - t * 0.7));
    float w3 = sin((p1.x - p2.y) * 2.5 + t * 0.9);

    float c = abs(w1 + w2 + w3 * 0.6) / 2.6;
    return pow(clamp(1.0 - c, 0.0, 1.0), 4.2);
}

void MAIN()
{
    float upFacing = clamp(VAR_WORLD_NORMAL.y, 0.0, 1.0);
    float c1 = causticPattern(VAR_WORLD_POSITION.xz, uTime);
    float c2 = causticPattern(VAR_WORLD_POSITION.xz * 1.45 + vec2(42.0, -19.0), uTime * 0.85);
    float caustics = (c1 * 0.65 + c2 * 0.45) * (0.25 + 0.75 * upFacing);

    // Subtle organic grain variation across sand/coral surface
    float grain = sin(VAR_WORLD_POSITION.x * 0.17) * cos(VAR_WORLD_POSITION.z * 0.17) * 0.05;
    vec3 baseRgb = clamp(uBaseColor.rgb + vec3(grain), 0.0, 1.0);

    vec3 causticGlow = vec3(0.32, 0.84, 0.98) * caustics * uCausticStrength;
    BASE_COLOR = vec4(baseRgb, 1.0);
    EMISSIVE_COLOR = causticGlow * 0.55;
    ROUGHNESS = 0.82;
    METALNESS = 0.02;
}
