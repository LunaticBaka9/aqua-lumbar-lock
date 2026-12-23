// Retro 1990s OpenGL / Win95 3D Maze fragment shader (per-theme configurable):
// - Accurate sRGB -> Linear texture decode paired with SceneEnvironment.TonemapModeLinear
// - Per-theme ambient & main light, N/S vs E/W fake contrast, floor/ceiling brightness balance
// - Per-theme wall/floor/ceiling contact fake-AO (UV seam + baked vertex UV1.x)
// - Per-theme DOOM-style COLORMAP distance darkening + linear fog tint
// - Optional per-theme 4x4 Bayer ordered dithering & perceptual sRGB color quantization

float bayer4x4(vec2 fragCoord)
{
    int x = int(mod(floor(fragCoord.x), 4.0));
    int y = int(mod(floor(fragCoord.y), 4.0));
    int idx = y * 4 + x;
    if (idx == 0)  return 0.0 / 16.0;
    if (idx == 1)  return 8.0 / 16.0;
    if (idx == 2)  return 2.0 / 16.0;
    if (idx == 3)  return 10.0 / 16.0;
    if (idx == 4)  return 12.0 / 16.0;
    if (idx == 5)  return 4.0 / 16.0;
    if (idx == 6)  return 14.0 / 16.0;
    if (idx == 7)  return 6.0 / 16.0;
    if (idx == 8)  return 3.0 / 16.0;
    if (idx == 9)  return 11.0 / 16.0;
    if (idx == 10) return 1.0 / 16.0;
    if (idx == 11) return 9.0 / 16.0;
    if (idx == 12) return 15.0 / 16.0;
    if (idx == 13) return 7.0 / 16.0;
    if (idx == 14) return 13.0 / 16.0;
    return 5.0 / 16.0;
}

void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    // Decode RGBA8 sRGB texture bytes to linear working space (paired with TonemapModeLinear)
    vec3 linTex = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));

    vec3 nWorld = normalize(VAR_WORLD_NORMAL);
    float orientSrgb = 1.0;
    float rawAO = clamp(UV1.x, 0.30, 1.0);

    if (uLayerKind < 0.5) {
        // Walls: configurable N/S vs E/W fake contrast (soft 8-12% for Win95, strong for Nether)
        float nsWeight = abs(nWorld.z);
        orientSrgb = mix(1.0 - clamp(uFakeContrast, 0.0, 0.70), 1.0, nsWeight);

        // Floor/ceiling seam & vertical corner crease fake-AO
        float vEdge = min(UV0.y, 1.0 - UV0.y);
        float seamAO = mix(0.48, 1.0, smoothstep(0.0, 0.17, vEdge));
        float hEdge = min(UV0.x, 1.0 - UV0.x);
        float cornerAO = mix(0.76, 1.0, smoothstep(0.0, 0.09, hEdge));
        rawAO *= seamAO * cornerAO;
    } else if (uLayerKind < 1.5) {
        orientSrgb = clamp(uFloorShade, 0.35, 1.15);
    } else {
        orientSrgb = clamp(uCeilingShade, 0.35, 1.15);
    }

    float orientLin = pow(max(orientSrgb, 0.05), 2.2);
    float contactAO = mix(1.0, rawAO, clamp(uAoStrength, 0.0, 1.0));

    // Per-theme DOOM-style distance darkening curve (0.0 = bright even Win95, ~1.0 = moody torch)
    float camDist = length(VAR_WORLD_POSITION - uCameraPos);
    float torchFalloff = 1.0 / (1.0 + 0.0022 * camDist + 0.0000080 * camDist * camDist);
    float farShadow = mix(1.0, 0.14, smoothstep(130.0, 720.0, camDist));
    float doomCurve = clamp(torchFalloff * 0.70 + farShadow * 0.30, 0.06, 1.0);
    float depthShade = mix(1.0, doomCurve, clamp(uDepthDarken, 0.0, 1.0));

    // Per-theme ambient + directional fill lighting
    vec3 sunDir = normalize(vec3(0.32, 0.56, 0.76));
    float ndl = max(dot(nWorld, sunDir), 0.0);
    float lightEnergy = max(0.05, uAmbientLight + uMainLight * (0.45 + 0.55 * ndl));

    // Warm golden beacon spill around the spinning exit trophy
    float goalDist = length(VAR_WORLD_POSITION - uGoalPos);
    float goalGlow = 1.0 / (1.0 + 0.006 * goalDist + 0.00024 * goalDist * goalDist);

    vec3 litLin = linTex * orientLin * contactAO * depthShade * lightEnergy
        + linTex * vec3(0.46, 0.31, 0.08) * goalGlow * contactAO * uGoalGlowStrength;

    // Subtle per-theme linear fog blend before dithering so distance gradients dither cleanly
    vec3 fogLin = pow(max(uFogColor, vec3(0.0)), vec3(2.2));
    float fogT = smoothstep(uFogNear, max(uFogNear + 1.0, uFogFar), camDist);
    litLin = mix(litLin, fogLin, clamp(fogT * uFogStrength, 0.0, 1.0));

    // Optional per-theme 4x4 Bayer ordered dithering + perceptual sRGB color quantization
    if (uQuantizeLevels > 1.5) {
        vec3 srgbCol = pow(max(litLin, vec3(0.0)), vec3(1.0 / 2.2));
        float bayer = bayer4x4(gl_FragCoord.xy) - 0.5;
        srgbCol += (bayer / uQuantizeLevels) * clamp(uDitherStrength, 0.0, 1.5);
        srgbCol = floor(clamp(srgbCol, 0.0, 1.0) * uQuantizeLevels + 0.5) / uQuantizeLevels;
        litLin = pow(max(srgbCol, vec3(0.0)), vec3(2.2));
    }

    float sceneMix = clamp(uSceneLightMix, 0.0, 0.85);
    BASE_COLOR = vec4(litLin * sceneMix, 1.0);
    EMISSIVE_COLOR = litLin * (1.0 - sceneMix * 0.42);
    ROUGHNESS = uRoughness;
    METALNESS = uMetalness;
    SPECULAR_AMOUNT = uSpecAmount;
}
