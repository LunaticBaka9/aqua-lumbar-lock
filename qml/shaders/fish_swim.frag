VARYING vec3 vLocalPos;
VARYING vec2 vUv;

float causticFlicker(vec2 p, float t)
{
    float a = sin(p.x * 0.045 + t * 1.4) * cos(p.y * 0.045 - t * 1.1);
    float b = sin((p.x + p.y) * 0.035 - t * 1.7);
    return clamp((a + b) * 0.5 + 0.5, 0.0, 1.0);
}

void MAIN()
{
    // vUv.x: 0.0 = tail tip, 1.0 = nose tip
    // vUv.y: 0.0 = belly, 1.0 = dorsal top
    float u = vUv.x;
    float v = vUv.y;

    vec3 col = vec3(1.0, 0.45, 0.12);

    if (uSpecies < 0.5) {
        // 0: Clownfish (vibrant orange with 3 white bands & crisp dark outlines)
        col = mix(vec3(0.95, 0.32, 0.05), vec3(1.0, 0.52, 0.12), v);
        float band1 = abs(u - 0.78);
        float band2 = abs(u - 0.50);
        float band3 = abs(u - 0.23);
        float d = min(band1, min(band2, band3));
        if (d < 0.055) {
            col = vec3(0.97, 0.96, 0.93);
        } else if (d < 0.072) {
            col = vec3(0.08, 0.08, 0.09);
        }
        if (u < 0.12) {
            col = mix(col, vec3(0.09, 0.09, 0.10), smoothstep(0.12, 0.04, u));
        }
    } else if (uSpecies < 1.5) {
        // 1: Regal Blue Tang (royal blue, black palette stripe, bright yellow tail)
        col = mix(vec3(0.06, 0.28, 0.84), vec3(0.14, 0.48, 0.96), v);
        if (u < 0.25) {
            col = vec3(1.0, 0.86, 0.10);
        } else if (v > 0.48 && u > 0.28 && u < 0.82) {
            float oval = length(vec2((u - 0.56) * 3.4, (v - 0.62) * 5.2));
            if (oval < 0.82 && oval > 0.34) {
                col = vec3(0.05, 0.09, 0.20);
            }
        }
    } else if (uSpecies < 2.5) {
        // 2: Yellow Tang (luminous lemon-gold body)
        col = mix(vec3(0.94, 0.76, 0.04), vec3(1.0, 0.95, 0.22), v);
    } else if (uSpecies < 3.5) {
        // 3: Moorish Idol (bold black, pearl white, golden rear)
        col = vec3(0.95, 0.96, 0.98);
        if (u < 0.45 && u > 0.22) {
            col = vec3(0.98, 0.80, 0.15);
        }
        if ((u > 0.56 && u < 0.74) || (u > 0.18 && u < 0.30) || u < 0.15) {
            col = vec3(0.08, 0.10, 0.14);
        }
    } else if (uSpecies < 4.5) {
        // 4: Flame Angelfish (fiery red-orange with dark vertical bars & sapphire tail edge)
        col = mix(vec3(0.96, 0.16, 0.07), vec3(1.0, 0.48, 0.09), smoothstep(0.15, 0.75, u));
        float bars = abs(fract(u * 6.5) - 0.5);
        if (u > 0.26 && u < 0.72 && bars < 0.14) {
            col = vec3(0.10, 0.06, 0.12);
        }
        if (u < 0.16) {
            col = mix(col, vec3(0.12, 0.36, 0.95), smoothstep(0.16, 0.04, u));
        }
    } else {
        // 5: Neon Tetra (silver-blue body, electric cyan stripe, crimson rear)
        col = vec3(0.75, 0.88, 0.96);
        if (v > 0.48 && v < 0.64 && u > 0.28) {
            col = vec3(0.02, 0.96, 1.0);
        } else if (v <= 0.48 && u < 0.56) {
            col = vec3(0.98, 0.14, 0.26);
        }
    }

    // Eye detail near head (+Z side, u ~ 0.85, v ~ 0.58)
    float eyeDist = length(vec2((u - 0.85) * 1.4, (v - 0.58) * 1.1));
    if (eyeDist < 0.055) {
        col = vec3(0.96, 0.98, 1.0);
        if (eyeDist < 0.032) {
            col = vec3(0.03, 0.04, 0.06);
        }
    }

    // Subtle animated underwater caustic shimmer on dorsal side
    float caust = causticFlicker(VAR_WORLD_POSITION.xz, uTime) * max(0.0, VAR_WORLD_NORMAL.y);
    vec3 litColor = col + vec3(0.14, 0.32, 0.38) * caust * 0.35;

    BASE_COLOR = vec4(litColor, 1.0);
    ROUGHNESS = 0.28;
    METALNESS = 0.08;
    EMISSIVE_COLOR = col * (uSpecies > 4.5 ? 0.32 : 0.12);
}
