#version 440
// A slab of glass: bends what is behind it near the rim, blurs it in the middle,
// adds a tint and catches light along the edge. Where the picture is too bright for
// the letters on top (too dark, for dark letters), it dims it just enough to read them.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;      // of the glass, in pixels
    float margin;   // extra backdrop around the glass, in pixels
    float corner;
    float bend;     // how far the rim shifts the picture, in pixels
    float softness; // blur in the middle, in pixels
    float tintAmount;
    float shine;
    vec4 tint;
    vec4 halo;      // colour glowing from the edge, its strength in alpha
    vec4 touch;     // where the glass was pressed (x, y), how strongly (z), how wide (w)
    float limit;    // the brightest grey the letters can stand on, or the darkest for dark letters
    float zoom;
    float dots;     // real pixels of the screen for each of ours
};
layout(binding = 1) uniform sampler2D behind;

float shape(vec2 p) {
    vec2 q = abs(p - size * 0.5) - size * 0.5 + corner;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - corner;
}

// `lod` counts in our pixels: 3 looks at patches of 8 by 8, on any screen.
vec4 look(vec2 p, float lod) {
    return textureLod(behind, (p + margin) / (size + 2.0 * margin), lod + log2(max(dots, 1.0)));
}

vec4 blurred(vec2 p, float radius) {
    float lod = max(0.0, log2(max(radius, 1.0)) - 1.0);
    vec4 sum = look(p, lod) * 2.0;
    for (int i = 0; i < 12; i++) {
        float a = float(i) * 2.39996;
        float r = radius * sqrt((float(i) + 0.5) / 12.0);
        sum += look(p + vec2(cos(a), sin(a)) * r, lod);
    }
    return sum / 14.0;
}

float linear(float c) {
    return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

// The grey that looks as bright as this colour
float grey(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    float l = dot(vec3(linear(c.r), linear(c.g), linear(c.b)), vec3(0.2126, 0.7152, 0.0722));
    return l <= 0.0031308 ? l * 12.92 : 1.055 * pow(l, 1.0 / 2.4) - 0.055;
}

// How much black (or white, for a pale tint) brings this colour to the wanted grey
float dimming(vec4 colour, float wanted, float pale) {
    // Nobody knows what is behind where the game isn't, so expect the worst there.
    float here = grey(colour.rgb + (1.0 - colour.a) * (1.0 - pale));
    float gap = pale > 0.5 ? wanted - here : here - wanted;
    return clamp(gap / max(abs(here - pale), 0.0001), 0.0, 1.0);
}

void main() {
    vec2 p = qt_TexCoord0 * size;
    float d = shape(p);
    vec2 e = vec2(0.75, 0.0);
    vec2 n = vec2(shape(p + e.xy) - shape(p - e.xy), shape(p + e.yx) - shape(p - e.yx));
    n = n / max(length(n), 0.0001);

    float band = min(26.0, min(size.x, size.y) * 0.5);
    float rim = clamp(1.0 + d / band, 0.0, 1.0);  // 0 inside, 1 at the edge
    float lens = 1.0 - sqrt(max(0.0, 1.0 - rim * rim));
    vec2 shift = -n * lens * bend;
    float radius = mix(softness, softness * 0.25, lens);

    vec4 mid = blurred(p + shift, radius);
    float red = look(p + shift * 1.10, 1.0).r;
    float blue = look(p + shift * 0.90, 1.0).b;
    vec4 back = vec4(mix(mid.r, red, lens * 0.5), mid.g, mix(mid.b, blue, lens * 0.5), mid.a);
    // Glass deepens colour a little.
    float dull = dot(back.rgb, vec3(0.299, 0.587, 0.114));
    back.rgb = clamp(mix(vec3(dull), back.rgb, 1.25), 0.0, back.a);

    vec4 colour = back * (1.0 - tintAmount) + vec4(tint.rgb, 1.0) * tintAmount;

    // A glow that comes in from the edge.
    float glow = halo.a * (0.80 * exp(d / 4.0) + 0.34 * exp(d / 20.0));
    colour = mix(colour, vec4(halo.rgb, 1.0), clamp(glow, 0.0, 1.0));

    // Light from the top left, and its weaker echo at the opposite edge.
    vec2 sun = normalize(vec2(-0.55, -0.84));
    float facing = dot(n, sun);
    float line = smoothstep(-2.4, -0.9, d) * (1.0 - smoothstep(-0.7, 0.2, d));
    float glint = line * (0.16 + 0.75 * pow(max(facing, 0.0), 2.0) + 0.42 * pow(max(-facing, 0.0), 2.0));
    float sheen = clamp((lens * 0.10 * max(facing, 0.0) + 0.05 * (1.0 - qt_TexCoord0.y)) * shine, 0.0, 1.0);

    // Keep the letters readable. The rim has none, so it stays as clear as it is.
    // Dimming goes towards black, or white for a pale tint: unlike more tint, that keeps the colours alive.
    float pale = step(limit, grey(tint.rgb));
    float most = pale > 0.5 ? limit : (limit - sheen) / (1.0 - sheen);
    float inside = smoothstep(-3.0 * zoom, -9.0 * zoom, d);
    // First the whole neighbourhood, a little further than it has to be, so that what is in it keeps its shape.
    vec4 around = blurred(p + shift, 40.0);
    around = around * (1.0 - tintAmount) + vec4(tint.rgb, 1.0) * tintAmount;
    colour = mix(colour, vec4(vec3(pale), 1.0), inside * dimming(around, mix(most, pale, 0.14), pale));
    // Then whatever still stands out.
    for (int i = 0; i < 2; i++)
        colour = mix(colour, vec4(vec3(pale), 1.0), inside * dimming(colour, most, pale));

    vec2 away = (p - touch.xy) / max(touch.w, 1.0);
    float pressed = touch.z * exp(-dot(away, away));
    float light = clamp(glint * shine + sheen + pressed, 0.0, 1.0);
    colour = colour * (1.0 - light) + vec4(light);

    fragColor = colour * (1.0 - smoothstep(-0.6, 0.6, d)) * qt_Opacity;
}
