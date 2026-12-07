void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    if (tex.a < uAlphaCutoff) {
        discard;
    }

    // Restrained dual-scrolling lightplay caustics (no chalky highlight clipping on white gravel)
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.011 + vec2(uTime * 0.048, uTime * 0.032);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.016 + vec2(-uTime * 0.038, uTime * 0.044);
    float c1 = texture(uCausticsMap, cUv1).r;
    float c2 = texture(uCausticsMap, cUv2).r;
    float caust = pow(clamp((c1 + c2) * 0.58, 0.0, 1.0), 1.35);

    // Upward-facing sand & coral tops receive soft turquoise caustics; crevices stay rich and deep
    float upLight = 0.12 + 0.88 * max(0.0, VAR_WORLD_NORMAL.y);

    // Natural MA3 underwater saturation & back-reef depth darkening (Z from 0 down to -100)
    float depthFade = clamp((-VAR_WORLD_POSITION.z - 18.0) / 88.0, 0.0, 1.0);
    vec3 richBase = tex.rgb * 0.86;
    vec3 tinted = mix(richBase, richBase * vec3(0.46, 0.68, 0.88), depthFade * 0.52);

    // Modulate caustic gain down on bright white gravel so it shimmers instead of blowing out
    float luma = dot(tinted, vec3(0.299, 0.587, 0.114));
    float highlightGuard = mix(1.0, 0.48, smoothstep(0.45, 0.85, luma));

    BASE_COLOR = vec4(tinted, 1.0);
    EMISSIVE_COLOR = tinted * 0.04 + tinted * vec3(0.32, 0.78, 0.96) * caust * upLight * uCausticStrength * highlightGuard;
    ROUGHNESS = 0.86;
    METALNESS = 0.02;
}
