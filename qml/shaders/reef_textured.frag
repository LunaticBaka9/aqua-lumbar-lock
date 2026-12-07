void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    if (tex.a < uAlphaCutoff) {
        discard;
    }

    // Authentic dual-scrolling lightplay caustics dancing over coral reef & gravel floor
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.012 + vec2(uTime * 0.055, uTime * 0.036);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.018 + vec2(-uTime * 0.044, uTime * 0.051);
    float c1 = texture(uCausticsMap, cUv1).r;
    float c2 = texture(uCausticsMap, cUv2).r;
    float caust = clamp((c1 + c2) * 0.72, 0.0, 1.0);

    // Upward-facing surfaces (sand, top of corals & cave arch) catch stronger sunlight ripples
    float upLight = 0.22 + 0.78 * max(0.0, VAR_WORLD_NORMAL.y);

    // Subtle underwater blue-teal depth haze toward back reef (Z from 0 down to -100)
    float depthFade = clamp((-VAR_WORLD_POSITION.z - 15.0) / 95.0, 0.0, 1.0);
    vec3 tinted = mix(tex.rgb, tex.rgb * vec3(0.55, 0.79, 0.98), depthFade * 0.45);

    BASE_COLOR = vec4(tinted, 1.0);
    EMISSIVE_COLOR = tinted * 0.18 + tinted * vec3(0.44, 0.90, 1.0) * caust * upLight * uCausticStrength;
    ROUGHNESS = 0.80;
    METALNESS = 0.02;
}
