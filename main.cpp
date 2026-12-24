#include <cmath>
#include <iostream>

namespace {
constexpr double weighted_score(double demand, double coverage_gap, double proximity,
                                double demand_weight, double coverage_weight,
                                double travel_weight, double shift_load) {
    const double total = demand_weight + coverage_weight + travel_weight;
    if (total <= 0.0) return -1.0;
    return 100.0 * ((demand_weight * demand + coverage_weight * coverage_gap +
                     travel_weight * proximity) / total - 0.08 * shift_load);
}
}  // namespace

int main() {
    const double score = weighted_score(0.8, 0.6, 0.9, 0.55, 0.30, 0.15, 0.25);
    if (!std::isfinite(score) || score < 0.0 || score > 100.0) {
        std::cerr << "DRIVE core validation failed.\n";
        return 1;
    }
    if (weighted_score(0.5, 0.5, 0.5, 0.0, 0.0, 0.0, 0.0) != -1.0) {
        std::cerr << "DRIVE zero-weight validation failed.\n";
        return 1;
    }
    std::cout << "DRIVE C++17 core validation passed.\n";
    return 0;
}
