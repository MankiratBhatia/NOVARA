/* A small path tracer for NOVARA's own artwork: stone discs (Core) and the lens ring (Focus).
   render disc <variant> <w> <h> <samples> <out.raw>   |   render ring 0 <w> <h> <samples> <out.raw> */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <omp.h>
typedef struct { double x, y, z; } V;
static V v(double x, double y, double z) { V r = {x, y, z}; return r; }
static V add(V a, V b) { return v(a.x + b.x, a.y + b.y, a.z + b.z); }
static V sub(V a, V b) { return v(a.x - b.x, a.y - b.y, a.z - b.z); }
static V mul(V a, double s) { return v(a.x * s, a.y * s, a.z * s); }
static V had(V a, V b) { return v(a.x * b.x, a.y * b.y, a.z * b.z); }
static double dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static V cross(V a, V b) { return v(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x); }
static V norm(V a) { return mul(a, 1 / sqrt(dot(a, a))); }
static double rnd(uint64_t *s) { *s ^= *s << 13; *s ^= *s >> 7; *s ^= *s << 17; return (*s >> 11) * 0x1p-53; }
static double hs(int a, int b, int c, int k) { uint32_t h = a * 374761393u + b * 668265263u + c * 2147483647u + k * 1274126177u; h = (h ^ (h >> 13)) * 1274126177u; h ^= h >> 16; h *= 2246822519u; h ^= h >> 13; return (h & 0xffffff) / 16777216.; }
static V hex(int c) { return v(pow((c >> 16) / 255., 2.2), pow((c >> 8 & 255) / 255., 2.2), pow((c & 255) / 255., 2.2)); }
static int ring, var; static double T;
/* base, chip a, chip b, chip size, amount, thickness*100 */
static const int K[12][6] = {
 {0xf1efe6, 0x1b1a1f, 0xd9583b, 24, 62, 34}, {0xd9583b, 0xf1efe6, 0x5a1626, 16, 30, 20}, {0x1f4e56, 0xf1efe6, 0xe5a83a, 20, 48, 46}, {0xe5a83a, 0x1b1a1f, 0xf1efe6, 13, 24, 16},
 {0x3a1d3f, 0xe9a9b4, 0xf1efe6, 26, 55, 38}, {0xe9a9b4, 0xd9583b, 0x3a1d3f, 18, 42, 24}, {0x1b1a1f, 0xf1efe6, 0xf1efe6, 22, 52, 28}, {0x6d8a5b, 0xf1efe6, 0x1f4e56, 15, 30, 18},
 {0xf1efe6, 0x1f4e56, 0xe5a83a, 40, 78, 52}, {0xd9583b, 0x1b1a1f, 0xe9a9b4, 30, 66, 40}, {0xc9d6d3, 0x3a1d3f, 0xd9583b, 12, 26, 14}, {0x5a1626, 0xe5a83a, 0xe9a9b4, 20, 38, 30}};
static V stone(V p) { const int *k = K[var]; double s = k[3] * .0085; V q = mul(p, 1 / s); int X = floor(q.x), Y = floor(q.y), Z = floor(q.z); double d1 = 9, d2 = 9; int id = 0;
  for (int a = -1; a < 2; a++) for (int b = -1; b < 2; b++) for (int c = -1; c < 2; c++) { int x = X + a, y = Y + b, z = Z + c; V o = v(x + hs(x, y, z, 1) - q.x, y + hs(x, y, z, 2) - q.y, z + hs(x, y, z, 3) - q.z);
    double d = fabs(o.x) * .55 + fabs(o.y) * .55 + sqrt(dot(o, o)) * .5 + fabs(o.z) * .4; if (d < d1) { d2 = d1; d1 = d; id = (int)(hs(x, y, z, 4) * 1e6); } else if (d < d2) d2 = d; }
  V base = hex(k[0]); if (id % 100 < k[4] && d2 - d1 > .13) return mul(hex(id / 100 % 100 < 62 ? k[1] : k[2]), .9 + .2 * (id % 7) / 7.); return mul(base, .93 + .1 * hs((int)(p.x * 190), (int)(p.y * 190), (int)(p.z * 190), 9)); }
static double sdf(V p) { if (ring) { double r = sqrt(p.x * p.x + p.y * p.y), an = atan2(p.y, p.x), outer = sqrt(pow(fmax(fabs(r - 1.0) - .03, 0), 2) + pow(fmax(fabs(p.z) - .12, 0), 2)) - .03;
      double kn = .0035 * (.5 + .5 * tanh(3 * sin(an * 170))) * (r > 1.035); double lip = sqrt(pow(r - .945, 2) + pow(p.z - .07, 2)) - .02; return fmin(outer + kn, lip) * .8; }
  double r = sqrt(p.x * p.x + p.z * p.z), b = .022, dx = r - (1 - b), dy = fabs(p.y) - (T / 2 - b); return fmin(fmax(dx, dy), 0) + sqrt(pow(fmax(dx, 0), 2) + pow(fmax(dy, 0), 2)) - b; }
static int hit(V o, V d, double *t, V *n, double mx) { double a = *t; for (int i = 0; i < 220; i++) { V p = add(o, mul(d, a)); double k = sdf(p); if (k < 2e-4) { double e = 4e-4; *t = a;
      *n = norm(v(sdf(add(p, v(e, 0, 0))) - sdf(sub(p, v(e, 0, 0))), sdf(add(p, v(0, e, 0))) - sdf(sub(p, v(0, e, 0))), sdf(add(p, v(0, 0, e))) - sdf(sub(p, v(0, 0, e))))); return 1; } a += k; if (a > mx) return 0; } return 0; }
static V L;
static V env(V d) { double u = .5 + .5 * d.y, a = dot(d, L), s = 0; if (a > .86) s = 7; double side = d.x > .72 && fabs(d.y) < .5 ? 1.6 : 0; double c = .22 + .55 * u * u + side; return v(c + s, c * .985 + s, c * .96 + s); }
static V trace(V o, V d, uint64_t *r, int dep, double *al) { double t = 1e-3; V n; if (!hit(o, d, &t, &n, dep ? 5 : 14)) { if (al) *al = 0; return env(d); } if (al) *al = 1; V p = add(o, mul(d, t)), q = add(p, mul(n, 3e-3)), col; double gl, rough;
  if (ring) { double rr = sqrt(p.x * p.x + p.y * p.y); if (rr < .962 && p.z > .045) { col = v(.62, .6, .57); gl = 1; rough = .05; V m = sub(d, mul(n, 2 * dot(n, d))); if (dep < 3) return had(col, trace(q, norm(add(m, mul(v(rnd(r) - .5, rnd(r) - .5, rnd(r) - .5), rough))), r, dep + 1, 0)); return mul(col, .4); }
    col = v(.022, .016, .018); gl = 1.1; rough = .14; }
  else { col = stone(v(p.x + var * 3.1, p.y, p.z)); gl = .9; rough = .05; }
  double c = 0, z = rnd(r) * 6.2831853, w = rnd(r); V tn = norm(cross(L, v(.3, .1, .9))), bt = cross(L, tn); V ld = norm(add(L, mul(add(mul(tn, cos(z)), mul(bt, sin(z))), .3 * sqrt(w)))); double ln = dot(n, ld); if (ln > 0) { double t2 = 1e-3; V nn; if (!hit(q, ld, &t2, &nn, 5)) c = ln * 1.25; }
  V out = mul(col, c); if (dep < 2) { double a = 6.2831853 * rnd(r), y = 1 - 2 * rnd(r), s = sqrt(1 - y * y); V h = norm(add(n, v(s * cos(a) * .999, y * .999, s * sin(a) * .999))); double t2 = 1e-3; V nn; V e = v(.05, .05, .05); if (!hit(q, h, &t2, &nn, 5)) { double u = .5 + .5 * h.y; e = v(.36 + .5 * u, .36 + .49 * u, .36 + .47 * u); } else e = mul(col, .4); out = add(out, had(col, e)); }
  if (dep < 2) { double cs = fmax(0, -dot(n, d)), f = (.04 + .96 * pow(1 - cs, 5)) * gl; V m = sub(d, mul(n, 2 * dot(n, d))); out = add(out, mul(trace(q, norm(add(m, mul(v(rnd(r) - .5, rnd(r) - .5, rnd(r) - .5), rough))), r, dep + 1, 0), f * .8)); }
  return out; }
int main(int c, char **a) { ring = !strcmp(a[1], "ring"); var = atoi(a[2]); int W = atoi(a[3]), H = atoi(a[4]), S = atoi(a[5]); T = K[var][5] / 100.; L = norm(v(-.55, .8, .62)); double el = ring ? 0 : 19 * .01745329; V fw = v(0, -sin(el), -cos(el)), up = v(0, cos(el), -sin(el)), rt = v(1, 0, 0); double sc = 1.12;
  float *o = calloc(4L * W * H, 4);
  #pragma omp parallel for schedule(dynamic, 4)
  for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) { uint64_t r = ((uint64_t)(y * W + x) + 1) * 0x9E3779B97F4A7C15ull; for (int i = 0; i < 4; i++) rnd(&r); V s = {0}; double A = 0;
    for (int i = 0; i < S; i++) { double u = (2 * (x + rnd(&r)) / W - 1) * sc, w = (1 - 2 * (y + rnd(&r)) / H) * sc * H / W, al; V p = add(add(mul(rt, u), mul(up, w)), mul(fw, -6)); V k = trace(p, fw, &r, 0, &al); if (al > 0) { k.x = fmin(k.x, 5); k.y = fmin(k.y, 5); k.z = fmin(k.z, 5); s = add(s, k); A += 1; } }
    float *z = o + 4L * (y * W + x); z[0] = s.x / S; z[1] = s.y / S; z[2] = s.z / S; z[3] = A / S; }
  FILE *f = fopen(a[6], "wb"); fwrite(o, 16, (long)W * H, f); return fclose(f); }
