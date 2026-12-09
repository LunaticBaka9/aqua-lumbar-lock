void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    if (tex.a < uAlphaCutoff) {
        discard;
    }

    vec3 nWorld = normalize(VAR_WORLD_NORMAL);
    float upFacing = clamp(nWorld.y, -1.0, 1.0);
    float topExposure = smoothstep(-0.35, 0.85, upFacing);

    // Preserve natural coral & gravel vibrancy under Filmic tonemapping
    float rawLuma = dot(tex.rgb, vec3(0.299, 0.587, 0.114));
    vec3 richBase = clamp(mix(vec3(rawLuma), tex.rgb, 1.08), 0.0, 1.0);

    // Carve deep shadow pockets inside rock crevices and beneath coral overhangs
    // while giving upward-facing ridges & upper elkhorn coral crisp top-down light
    float creviceAO = mix(0.56, 1.05, topExposure);

    // Separate bright warm foreground sand (Z near 0) from deeper, cooler rear reef (Z -> -100),
    // while keeping tall upper corals (elkhorn, gorgonia, cauliflower) sunlit in the upper water
    float depthFade = smoothstep(8.0, 96.0, -VAR_WORLD_POSITION.z);
    float heightLift = smoothstep(4.0, 46.0, VAR_WORLD_POSITION.y);
    float effectiveDepth = depthFade * (1.0 - 0.55 * heightLift);

    vec3 shadedBase = richBase * creviceAO;
    vec3 depthColor = shadedBase * vec3(0.54, 0.76, 0.90) * mix(1.0, 0.78, effectiveDepth);
    vec3 tinted = mix(shadedBase, depthColor, effectiveDepth * 0.58);

    // Crisp dual-scrolling lightplay caustics with fine web detail across sand & coral shelves
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.012 + vec2(uTime * 0.048, uTime * 0.032);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.019 + vec2(-uTime * 0.040, uTime * 0.046);
    float c1 = texture(uCausticsMap, cUv1).r;
    float c2 = texture(uCausticsMap, cUv2).r;
    float caustWeb = pow(clamp((c1 + c2) * 0.58, 0.0, 1.0), 1.60);
    float caustSpark = pow(clamp(c1 * c2 * 2.2, 0.0, 1.0), 1.40) * 0.45;
    float caust = clamp(caustWeb + caustSpark, 0.0, 1.25);

    // Focus caustics on upward-facing surfaces & foreground gravel while keeping crevices deep
    float upCaustic = pow(max(0.0, upFacing), 1.35);
    float sandBoost = 1.0 + 0.28 * smoothstep(-14.0, -34.0, VAR_WORLD_POSITION.y)
        * smoothstep(-68.0, -6.0, VAR_WORLD_POSITION.z);

    // Guard bright white gravel highlights so caustics shimmer organically without flat clipping
    float luma = dot(tinted, vec3(0.299, 0.587, 0.114));
    float highlightGuard = mix(1.0, 0.42, smoothstep(0.46, 0.88, luma));

    BASE_COLOR = vec4(tinted, 1.0);
    EMISSIVE_COLOR = tinted * (0.025 * creviceAO)
        + tinted * vec3(0.54, 0.90, 1.00) * caust * (0.08 + 0.92 * upCaustic)
        * sandBoost * uCausticStrength * highlightGuard;
    ROUGHNESS = mix(0.84, 0.68, topExposure * 0.5);
    METALNESS = 0.02;
}
