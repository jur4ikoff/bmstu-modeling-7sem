"""Проверка аналитических решений, свойств и вырожденных графов."""
from fractions import Fraction as F
import random
import unittest

from main import example, solve


class StationaryTests(unittest.TestCase):
    def test_two_states(self):
        self.assertEqual(solve(example(2)).probabilities, (F(3, 5), F(2, 5)))

    def test_birth_death(self):
        self.assertEqual(solve(example(5)).probabilities,
                         (F(1, 7), F(2, 7), F(2, 7), F(4, 21), F(2, 21)))

    def test_directed_cycle(self):
        harmonic = sum(F(1, i) for i in range(1, 11))
        self.assertEqual(solve(example(10)).probabilities,
                         tuple(F(1, i) / harmonic for i in range(1, 11)))

    def test_scale_invariance(self):
        rates = example(5)
        original = solve(rates)
        scaled = solve([[F(x, 1000) for x in row] for row in rates])
        self.assertEqual(original.probabilities, scaled.probabilities)
        self.assertEqual(scaled.holding_times, tuple(t * 1000 for t in original.holding_times))

    def test_one_closed_class(self):
        result = solve([[0, 2, 0], [0, 0, 3], [0, 1, 0]])
        self.assertFalse(result.strongly_connected)
        self.assertEqual(result.probabilities, (0, F(1, 4), F(3, 4)))

    def test_absorbing_state(self):
        result = solve([[0, 2], [0, 0]])
        self.assertEqual(result.probabilities, (0, 1))
        self.assertEqual(result.holding_times, (F(0), None))

    def test_holding_times(self):
        self.assertEqual(solve(example(2)).holding_times, (F(3, 10), F(2, 15)))
        self.assertEqual(solve(example(5)).holding_times,
                         (F(1, 14), F(2, 21), F(1, 14), F(4, 105), F(1, 42)))
        self.assertEqual(solve(example(10)).holding_times, tuple(F(1, i * i) / sum(F(1, k) for k in range(1, 11)) for i in range(1, 11)))
        # Суммируются все исходящие стрелки; суммы столбцов здесь другие.
        self.assertEqual(solve([[0, 2, 3], [7, 0, 0], [11, 0, 0]]).holding_times,
                         (F(77, 600), F(11, 420), F(7, 440)))

    def test_multiple_closed_classes(self):
        for rates in ([[0, 0], [0, 0]], [[0, 1, 1], [0, 0, 0], [0, 0, 0]]):
            with self.assertRaisesRegex(ValueError, 'начального'):
                solve(rates)

    def test_diagonal_does_not_affect_results(self):
        for n in (2, 5, 10):
            rates = example(n)
            expected = solve(rates)
            for i in range(n):
                rates[i][i] = str(F((i + 1) * 100, 7))
            original_input = [row[:] for row in rates]
            self.assertEqual(solve(rates), expected)
            self.assertEqual(rates, original_input)
        self.assertEqual(solve([[9, 2], [0, 100]]), solve([[0, 2], [0, 0]]))
        # Самопереходы не должны превращать изолированные состояния в сообщающиеся.
        with self.assertRaisesRegex(ValueError, 'начального'):
            solve([[1, 0], [0, 2]])

    def test_invalid_input(self):
        for rates in ([], [[0]], [[0, -1], [1, 0]], [[-1, 1], [1, 0]],
                      [[0, 'nan'], [1, 0]], [[0, 'inf'], [1, 0]],
                      [[0, '1/0'], [1, 0]], [[0, 1], [1]]):
            with self.subTest(rates=rates), self.assertRaises(ValueError):
                solve(rates)

    def test_input_formats(self):
        self.assertEqual(solve([['', '0,5'], ['1/2', '0']]).probabilities, (F(1, 2), F(1, 2)))

    def test_random_reversible_chains(self):
        rng = random.Random(3)
        for n in range(2, 11):
            weights = [rng.randint(1, 20) for _ in range(n)]
            rates = [[F(0) for _ in range(n)] for _ in range(n)]
            for i in range(n):
                for j in range(i + 1, n):
                    flow = rng.randint(1, 10)
                    rates[i][j] = F(flow, weights[i])
                    rates[j][i] = F(flow, weights[j])
            self.assertEqual(solve(rates).probabilities, tuple(F(w, sum(weights)) for w in weights))


if __name__ == '__main__':
    unittest.main()
