void MAIN()
{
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
    vec3 tiltedNormal = vec3(NORMAL.x, NORMAL.y, NORMAL.z - dSwayDz * 0.45);
    float nLen = length(tiltedNormal);
    NORMAL = nLen > 1e-4 ? (tiltedNormal / nLen) : vec3(0.0, 1.0, 0.0);
}
