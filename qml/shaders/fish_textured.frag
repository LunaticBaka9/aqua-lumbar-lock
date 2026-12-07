VARYING vec3 vLocalPos;
VARYING vec2 vUv;

void MAIN()
{
    vec4 tex = texture(uBaseMap, vUv);
    if (tex.a < 0.30) {
        discard;
    }

    // Dual-scrolling Marine Aquarium 3 lightplay caustics projected across scales
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.015 + vec2(uTime * 0.068, uTime * 0.044);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.021 + vec2(-uTime * 0.054, uTime * 0.061);
    float caust = clamp((texture(uCausticsMap, cUv1).r + texture(uCausticsMap, cUv2).r) * 0.65, 0.0, 1.0);
    float upLight = 0.28 + 0.72 * max(0.0, VAR_WORLD_NORMAL.y);

    // Gentle distance tinting so fish deeper in the reef feel naturally submerged
    float depthFade = clamp((-VAR_WORLD_POSITION.z - 10.0) / 110.0, 0.0, 1.0);
    vec3 baseRgb = mix(tex.rgb, tex.rgb * vec3(0.68, 0.86, 1.0), depthFade * 0.32);

    BASE_COLOR = vec4(baseRgb, 1.0);
    EMISSIVE_COLOR = baseRgb * 0.26 + baseRgb * vec3(0.45, 0.92, 1.0) * caust * upLight * 0.50;
    ROUGHNESS = 0.32;
    METALNESS = 0.05;
}
