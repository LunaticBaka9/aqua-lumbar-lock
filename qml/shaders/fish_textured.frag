void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    // Keep delicate semi-transparent fin edges intact while trimming transparent cutout padding
    if (tex.a < 0.18) {
        discard;
    }

    // Subtle dual-scrolling Marine Aquarium 3 lightplay caustics across fish scales
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.014 + vec2(uTime * 0.062, uTime * 0.040);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.020 + vec2(-uTime * 0.048, uTime * 0.054);
    float caust = clamp((texture(uCausticsMap, cUv1).r + texture(uCausticsMap, cUv2).r) * 0.55, 0.0, 1.0);
    float upLight = 0.20 + 0.80 * max(0.0, VAR_WORLD_NORMAL.y);

    // Gentle deep-water cool tint only for fish cruising farther back toward the reef
    float depthFade = clamp((-VAR_WORLD_POSITION.z - 6.0) / 110.0, 0.0, 1.0);
    vec3 baseRgb = mix(tex.rgb, tex.rgb * vec3(0.72, 0.86, 0.98), depthFade * 0.28);

    BASE_COLOR = vec4(baseRgb, 1.0);
    EMISSIVE_COLOR = baseRgb * 0.14 + baseRgb * vec3(0.32, 0.78, 0.96) * caust * upLight * 0.24;
    ROUGHNESS = 0.36;
    METALNESS = 0.04;
}
