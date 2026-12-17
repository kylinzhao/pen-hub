/* pg_game.c: a round: the sound, the judging and the state file.
 *
 * This much of it reads the score and refuses one that breaks a rule of
 * games.md §3 with exit 2 and no sound, as synth seq refuses a bad key; the
 * round itself follows.
 */

#include "pg.h"

int game_run(void)
{
    static pg_score_t score;
    const char *path = arg_str("score", "");

    if (!path[0] || pg_score_load(path, &score) != 0)
        return 2; /* refused: no sound */
    return 0;
}

int calib_run(void)
{
    return 2;
}
