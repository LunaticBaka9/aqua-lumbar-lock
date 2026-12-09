// Lightweight 4x shader-level anisotropic sampling with negative mipmap LOD bias
// so turning fish stripes and delicate fin edges stay sharp at oblique angles.
vec4 sampleAniso4(sampler2D texMap, vec2 uv, float lodBiasScale)
{
    vec2 dx = dFdx(uv);
    vec2 dy = dFdy(uv);
    float lx = length(dx);
    float ly = length(dy);
    float lMax = max(lx, ly);
    float lMin = min(lx, ly);

    if (lMax <= lMin * 1.25 || lMax < 1e-6) {
        return textureGrad(texMap, uv, dx * lodBiasScale, dy * lodBiasScale);
    }

    float aniso = min(lMax / max(lMin, 1e-6), 4.0);
    vec2 majorAxis = (lx >= ly) ? dx : dy;
    float gradScale = (1.0 / aniso) * lodBiasScale;
    vec2 gdx = dx * gradScale;
    vec2 gdy = dy * gradScale;

    vec4 s0 = textureGrad(texMap, uv - majorAxis * 0.375, gdx, gdy);
    vec4 s1 = textureGrad(texMap, uv - majorAxis * 0.125, gdx, gdy);
    vec4 s2 = textureGrad(texMap, uv + majorAxis * 0.125, gdx, gdy);
    vec4 s3 = textureGrad(texMap, uv + majorAxis * 0.375, gdx, gdy);

    // Alpha-weighted RGB average prevents transparent padding from bleeding dark fringes
    float w0 = s0.a + 1e-4;
    float w1 = s1.a + 1e-4;
    float w2 = s2.a + 1e-4;
    float w3 = s3.a + 1e-4;
    vec3 rgb = (s0.rgb * w0 + s1.rgb * w1 + s2.rgb * w2 + s3.rgb * w3) / (w0 + w1 + w2 + w3);
    float a = 0.25 * (s0.a + s1.a + s2.a + s3.a);
    return vec4(rgb, a);
}

void MAIN()
{
    vec4 tex = sampleAniso4(uBaseMap, UV0, 0.70);
    // Keep delicate semi-transparent fin edges intact while trimming transparent cutout padding
    if (tex.a < 0.18) {
        discard;
    }

    vec3 nWorld = normalize(VAR_WORLD_NORMAL);
    vec3 vDir = normalize(VIEW_VECTOR);

    // Preserve vivid tropical fish saturation & crisp whites under Filmic tonemapping
    float luma = dot(tex.rgb, vec3(0.299, 0.587, 0.114));
    vec3 vibrant = clamp(mix(vec3(luma), tex.rgb, 1.12), 0.0, 1.0);

    // Keep foreground/midground fish free of cold-gray veil; apply only faint tint far back
    float depthFade = clamp((-VAR_WORLD_POSITION.z - 16.0) / 115.0, 0.0, 1.0);
    vec3 baseRgb = mix(vibrant, vibrant * vec3(0.82, 0.92, 0.99), depthFade * 0.18);

    // Directional top-to-bottom shading so dorsal backs glow while bellies keep natural shadow
    float dorsal = smoothstep(-0.20, 0.85, nWorld.y);
    float fresnel = pow(1.0 - abs(dot(nWorld, vDir)), 2.5);

    // Crisp dual-scrolling lightplay caustics rippling across upper fish scales
    vec2 cUv1 = VAR_WORLD_POSITION.xz * 0.015 + vec2(uTime * 0.064, uTime * 0.042);
    vec2 cUv2 = VAR_WORLD_POSITION.xz * 0.022 + vec2(-uTime * 0.050, uTime * 0.056);
    float caust = pow(clamp((texture(uCausticsMap, cUv1).r + texture(uCausticsMap, cUv2).r) * 0.58, 0.0, 1.0), 1.35);

    // Subtle luminous top-water translucency + wet rim catch on fins and dorsal ridge
    vec3 translucentLift = baseRgb * (0.10 + 0.11 * dorsal);
    vec3 rimGlow = mix(baseRgb, vec3(0.76, 0.94, 1.00), 0.35) * fresnel * (0.06 + 0.10 * dorsal);
    vec3 causticShimmer = baseRgb * vec3(0.56, 0.90, 1.00) * caust * (0.16 + 0.84 * dorsal) * 0.24;

    BASE_COLOR = vec4(baseRgb, 1.0);
    EMISSIVE_COLOR = translucentLift + rimGlow + causticShimmer;
    ROUGHNESS = 0.28;
    METALNESS = 0.06;
}
