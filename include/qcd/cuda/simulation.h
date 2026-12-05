#pragma once

#include <cstdint>

namespace simulation {
    class Simulation {
    public:
        void chain_initialization() {}
        std::uint64_t sweep() {}
        std::uint64_t measurement() {}
    };
} // namespace simulation