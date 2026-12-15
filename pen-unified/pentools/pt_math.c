/* pt_math.c: the arithmetic pentools needs, with no libm.
 *
 * sin and cos are the classic split: the argument is brought into [-pi/4, pi/4]
 * with pi/2 in two halves, then two short polynomials. exp and log are a Taylor
 * series around a power of two and around 1. Everything is double, and the
 * tests on the Mac compare each with the system's own result.
 */

#include "pt.h"

/* 2^k times m, for results that stay far from the underflow range. */
static double scale2(double m, int k)
{
    union {
        double d;
        u64 u;
    } v;
    int e;

    if (m == 0.0)
        return m;
    v.d = m;
    e = (int)((v.u >> 52) & 0x7ff) + k;
    if (e >= 0x7ff)
        return (v.u >> 63) ? -1e308 * 10.0 : 1e308 * 10.0;
    if (e <= 0)
        return 0.0;
    v.u = (v.u & 0x800fffffffffffffULL) | ((u64)e << 52);
    return v.d;
}

static double ksin(double x)
{
    static const double S1 = -1.66666666666666324348e-01, S2 = 8.33333333332248946124e-03,
                        S3 = -1.98412698298579493134e-04, S4 = 2.75573137070700676789e-06,
                        S5 = -2.50507602534068634195e-08, S6 = 1.58969099521155010221e-10;
    double z = x * x, r;

    r = S2 + z * (S3 + z * (S4 + z * (S5 + z * S6)));
    return x + z * x * (S1 + z * r);
}

static double kcos(double x)
{
    static const double C1 = 4.16666666666666019037e-02, C2 = -1.38888888888741095749e-03,
                        C3 = 2.48015872894767294178e-05, C4 = -2.75573143513906633035e-07,
                        C5 = 2.08757232129817482790e-09, C6 = -1.13596475577881948265e-11;
    double z = x * x, r;

    /* cos(x) = 1 - z/2 + z^2/24 - z^3/720 + ... with z = x^2. */
    r = z * z * (C1 + z * (C2 + z * (C3 + z * (C4 + z * (C5 + z * C6)))));
    return 1.0 - (0.5 * z - r);
}

/* x as r in [-pi/4, pi/4]; the quadrant is handed back in *quad. */
static double reduce(double x, int *quad)
{
    static const double PIO2_1 = 1.57079632673412561417e+00, PIO2_1T = 6.07710050650619224932e-11;
    double k = pt_floor(x / (PT_PI * 0.5) + 0.5);
    int n = ((int)k) & 3;

    *quad = n;
    return (x - k * PIO2_1) - k * PIO2_1T;
}

double pt_sin(double x)
{
    int q;
    double r = reduce(x, &q);

    if (q == 0)
        return ksin(r);
    if (q == 1)
        return kcos(r);
    if (q == 2)
        return -ksin(r);
    return -kcos(r);
}

double pt_cos(double x)
{
    int q;
    double r = reduce(x, &q);

    if (q == 0)
        return kcos(r);
    if (q == 1)
        return -ksin(r);
    if (q == 2)
        return -kcos(r);
    return ksin(r);
}

double pt_sqrt(double x)
{
    return __builtin_sqrt(x);
}

double pt_fabs(double x)
{
    union {
        double d;
        u64 u;
    } v;

    v.d = x;
    v.u &= 0x7fffffffffffffffULL;
    return v.d;
}

double pt_floor(double x)
{
    double r = (double)(i64)x;

    if (x < 0.0 && r != x)
        r -= 1.0;
    return r;
}

double pt_fmod(double a, double b)
{
    return a - b * pt_floor(a / b);
}

double pt_exp(double x)
{
    static const double LN2_HI = 6.93147180369123816490e-01, LN2_LO = 1.90821492927058770002e-10;
    double k, r, p;

    if (x > 709.0)
        return 1e308 * 10.0;
    if (x < -745.0)
        return 0.0;
    k = pt_floor(x / LN2_HI + 0.5);
    r = (x - k * LN2_HI) - k * LN2_LO;
    /* exp(r) for |r| <= ln(2)/2, Horner from the tenth power down. */
    p = 1.0 / 3628800.0;
    p = p * r + 1.0 / 362880.0;
    p = p * r + 1.0 / 40320.0;
    p = p * r + 1.0 / 5040.0;
    p = p * r + 1.0 / 720.0;
    p = p * r + 1.0 / 120.0;
    p = p * r + 1.0 / 24.0;
    p = p * r + 1.0 / 6.0;
    p = p * r + 0.5;
    p = p * r + 1.0;
    p = p * r + 1.0;
    return scale2(p, (int)k);
}

double pt_log(double x)
{
    static const double LN2 = 6.93147180559945309417e-01, SQRT2 = 1.41421356237309504880e+00;
    union {
        double d;
        u64 u;
    } v;
    double m, s, z;
    int e;

    if (!(x > 0.0))
        return -1e300;
    v.d = x;
    e = (int)((v.u >> 52) & 0x7ff);
    if (e == 0) { /* subnormal: bring it into the normal range first */
        v.d = x * 18014398509481984.0;
        e = (int)((v.u >> 52) & 0x7ff) - 54;
    }
    e -= 1023; /* the exponent, without its bias */
    v.u = (v.u & 0x000fffffffffffffULL) | 0x3ff0000000000000ULL; /* the mantissa in [1, 2) */
    m = v.d;
    if (m > SQRT2) {
        m *= 0.5;
        e += 1;
    }
    /* log(m) = 2 atanh(s) with s = (m-1)/(m+1), |s| <= 0.172. */
    s = (m - 1.0) / (m + 1.0);
    z = s * s;
    s = s * (2.0 + z * (2.0 / 3 + z * (2.0 / 5 + z * (2.0 / 7 + z * (2.0 / 9 + z * (2.0 / 11 + z * (2.0 / 13 + z * (2.0 / 15))))))));
    return (double)e * LN2 + s;
}

double pt_tanh(double x)
{
    double e;

    if (x > 20.0)
        return 1.0;
    if (x < -20.0)
        return -1.0;
    e = pt_exp(2.0 * x);
    return (e - 1.0) / (e + 1.0);
}

/* atan for |z| <= tan(pi/12): the odd powers to the twenty-first leave 3e-15. */
static double katan(double z)
{
    double z2 = z * z;

    return z * (1.0 - z2 * (1.0 / 3 - z2 * (1.0 / 5 - z2 * (1.0 / 7 - z2 * (1.0 / 9 - z2 * (1.0 / 11 - z2 * (1.0 / 13 - z2 * (1.0 / 15 - z2 * (1.0 / 17 - z2 * (1.0 / 19 - z2 / 21))))))))));
}

static double pt_atan(double z)
{
    static const double SQRT3 = 1.73205080756887729353, TAN15 = 0.26794919243112270647;

    if (z < 0.0)
        return -pt_atan(-z);
    if (z > 1.0)
        return PT_PI * 0.5 - pt_atan(1.0 / z);
    if (z > TAN15)
        return PT_PI / 6 + katan((z * SQRT3 - 1.0) / (SQRT3 + z));
    return katan(z);
}

double pt_atan2(double y, double x)
{
    if (x > 0.0)
        return pt_atan(y / x);
    if (x < 0.0)
        return y >= 0.0 ? pt_atan(y / x) + PT_PI : pt_atan(y / x) - PT_PI;
    if (y > 0.0)
        return PT_PI * 0.5;
    if (y < 0.0)
        return -PT_PI * 0.5;
    return 0.0;
}
