VARYING vec3 vLocalPos;
VARYING vec2 vUv;

void VMAIN()
{
    vLocalPos = VERTEX;
    vUv = UV0;

    // Fish nose is at +Z, tail extends toward -Z.
    // Keep head steady and smoothly increase sinusoidal wave amplitude toward the tail.
    float halfLen = max(uBodyHalfLen, 1.0);
    float spineNorm = clamp((0.32 - VERTEX.z / halfLen) / 1.32, 0.0, 1.0);
    float weight = spineNorm * spineNorm;

    float kWave = 2.45 / halfLen;
    float wavePhase = uTime * uTailSpeed + VERTEX.z * kWave + uPhase;
    float sway = sin(wavePhase) * uTailAmp * weight;

    VERTEX.x += sway;

    // Approximate lateral normal tilt for realistic shimmering specular highlights
    float dSwayDz = cos(wavePhase) * kWave * uTailAmp * weight;
    NORMAL = normalize(vec3(NORMAL.x, NORMAL.y, NORMAL.z - dSwayDz * 0.50));
}
