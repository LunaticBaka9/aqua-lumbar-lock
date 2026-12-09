void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    if (tex.a < uAlphaCutoff) {
        discard;
    }

    vec3 nWorld = normalize(VAR_WORLD_NORMAL);
    float upFacing = clamp(nWorld.y, -1.0, 1.0);
    float topExposure = smoothstep(-0.35, 0.85, upFacing);

    // CustomMaterial TextureInput samples raw sRGB bytes; decode to linear space before
    // QtQuick3D PBR lighting & Filmic tonemapping to eliminate chalky pale-gray washout
    vec3 linTex = pow(max(tex.rgb, vec3(0.0)), vec3(2.2)) * uAlbedoGain;

    // Restore rich Marine Aquarium 3 coral & rock saturation in linear space
    float linLuma = dot(linTex, vec3(0.2126, 0.7152, 0.0722));
    vec3 richBase = max(mix(vec3(linLuma), linTex, 1.16), vec3(0.0));

    // Deepen rock crevices, coral bases, and dark texture pleats while keeping lit ridges crisp
    float creviceAO = mix(0.54, 1.02, topExposure);
    float foldShade = mix(0.82, 1.00, smoothstep(0.015, 0.175, linLuma));
    vec3 shadedBase = richBase * creviceAO * foldShade;

    // Separate bright warm foreground sand (Z near 0) from deeper, cooler rear reef (Z -> -100),
    // while keeping tall upper corals (elkhorn, gorgonia, cauliflower) sunlit in the upper water
    float depthFade = smoothstep(8.0, 96.0, -VAR_WORLD_POSITION.z);
    float heightLift = smoothstep(4.0, 46.0, VAR_WORLD_POSITION.y);
    float effectiveDepth = depthFade * (1.0 - 0.55 * heightLift);

    vec3 depthColor = shadedBase * vec3(0.50, 0.76, 0.92) * mix(1.0, 0.76, effectiveDepth);
    vec3 tinted = mix(shadedBase, depthColor, effectiveDepth * 0.55);

    // Restrained dual-scrolling lightplay caustics (normalized from MA3 lightplay.png 0..0.32 range)
    // to give dappled animation in sand & crevices without whitening pale coral tops
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.013 + vec2(uTime * 0.048, uTime * 0.032);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.020 + vec2(-uTime * 0.040, uTime * 0.046);
    float c1 = texture(uCausticsMap, cUv1).r;
    float c2 = texture(uCausticsMap, cUv2).r;
    float caustWeb = pow(clamp((c1 + c2) * 1.95, 0.0, 1.15), 1.65);
    float caustSpark = pow(clamp(c1 * c2 * 14.0, 0.0, 1.0), 1.50) * 0.25;
    float caust = clamp(caustWeb + caustSpark, 0.0, 1.10);

    // Focus dappled caustics on upward-facing sand & rock ledges while keeping crevices deep
    float upCaustic = pow(max(0.0, upFacing), 1.20);
    float sandBoost = 1.0 + 0.22 * smoothstep(-14.0, -34.0, VAR_WORLD_POSITION.y)
        * smoothstep(-68.0, -6.0, VAR_WORLD_POSITION.z);

    // Linear-space highlight guard keeps bright gravel & pale corals rich instead of chalky white
    float finalLuma = dot(tinted, vec3(0.2126, 0.7152, 0.0722));
    float highlightGuard = mix(1.0, 0.28, smoothstep(0.16, 0.52, finalLuma));

    BASE_COLOR = vec4(tinted, 1.0);
    EMISSIVE_COLOR = tinted * (0.014 * creviceAO)
        + tinted * vec3(0.62, 0.92, 1.00) * caust * (0.14 + 0.86 * upCaustic)
        * sandBoost * uCausticStrength * highlightGuard;
    // Matte mineral/coral roughness & low specular prevent broad whitish glare on rocks & anemones
    ROUGHNESS = mix(0.96, 0.88, topExposure * 0.35);
    METALNESS = 0.0;
    SPECULAR_AMOUNT = 0.10;
}
