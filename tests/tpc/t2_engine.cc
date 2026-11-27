#include <cassert>
#include <iostream>
#include "mem/cache/prefetch/t2_engine.hh"
using namespace gem5::prefetch;
int main() {
    T2DeltaRun r; r.last=1000;
    for (unsigned k=1;k<=16;++k) {
        assert(r.sample(1000+8*k,16,4));
        assert(r.equal==k);
        assert(r.state==(k==16?T2DeltaRun::Strided:T2DeltaRun::Observation));
    }
    T2DeltaRun reverse; reverse.last=1000;
    for (unsigned k=1;k<=16;++k) assert(reverse.sample(1000-8*k,16,4));
    assert(reverse.state==T2DeltaRun::Strided && reverse.delta==-8);
    T2DeltaRun unstable; unstable.last=1000;
    uint64_t a=1000;
    for (unsigned k=1;k<=5;++k) { a+=k; assert(unstable.sample(a,16,4)); }
    assert(unstable.state==T2DeltaRun::NonStrided && unstable.changing==4);
    T2DeltaRun zero; zero.last=123;
    for (unsigned k=0;k<16;++k) assert(zero.sample(123,16,4));
    assert(zero.delta==0 && zero.state==T2DeltaRun::Strided);
    int64_t delta;
    assert(t2Delta(2,10,delta) && delta==-8);
    assert(!t2Delta(UINT64_MAX,0,delta));
    uint64_t target;
    assert(t2Target(1000,-8,16,target) && target==872);
    assert(!t2Target(4,-8,1,target));
    assert(!t2Target(UINT64_MAX,8,1,target));
    assert(!t2Target(0,INT64_MIN,1,target));
    assert(t2Distance(101,10,0,64)==11);
    assert(t2Distance(100000,1,0,64)==64);
    assert(t2Distance(0,0,0,64)==1);
    assert(t2Distance(UINT64_MAX,2,1,64)==64);
    T2Mean mean(2); assert(!mean.add(0));
    assert(mean.add(10) && mean.add(20) && mean.value()==15);
    assert(mean.add(40) && mean.value()==30);
    mean.clear(); assert(mean.value()==0);
    T2Loop loop(16, 16);
    assert(!loop.branch(200, 100, true, 10) && !loop.recognized());
    assert(loop.branch(200, 100, true, 30) && loop.recognized());
    assert(loop.generation == 1 && loop.loopPeriod() == 20);
    assert(!loop.branch(150, 120, true, 40));
    assert(!loop.branch(250, 252, false, 50));
    assert(!loop.branch(200, 100, true, 60) && loop.loopPeriod() == 25);
    assert(!loop.branch(150, 120, true, 70));
    assert(!loop.branch(200, 100, true, 80));
    assert(!loop.branch(150, 120, true, 90) && loop.filteredBranches == 1);
    assert(loop.branch(150, 120, true, 94));
    assert(loop.generation == 2 && loop.unfilteredBranches == 1);
    assert(loop.loopPeriod() == 4 && loop.nestedSwitches == 1);
    assert(!loop.branch(200, 100, true, 100));
    assert(loop.branch(200, 100, true, 125));
    assert(loop.generation == 3 && loop.loopPeriod() == 25);
    assert(!loop.branch(200, 110, true, 130));
    assert(loop.branch(200, 110, true, 134));
    assert(loop.target == 110 && loop.loopPeriod() == 4);
    assert(loop.branch(200, 202, false, 140));
    assert(!loop.recognized() && loop.loopPeriod() == 0);
    assert(!loop.branch(200, 110, true, 160));
    assert(loop.branch(200, 110, true, 163) && loop.loopPeriod() == 3);

    T2Loop bounded(1, 2);
    assert(!bounded.branch(200, 100, true, 10));
    assert(bounded.branch(200, 100, true, 20));
    for (uint64_t tick : {30, 50, 70, 90}) {
        const auto inner = tick < 70 ? 150 : 160;
        assert(!bounded.branch(inner, 120, true, tick));
        assert(!bounded.branch(200, 100, true, tick + 10));
    }
    assert(!bounded.branch(150, 120, true, 110));
    assert(bounded.filteredBranches == 0); // The old entry was evicted.
    assert(!bounded.branch(160, 120, true, 120));
    assert(bounded.filteredBranches == 1);
    assert(bounded.branch(150, 120, true, 130)); // Filtered noise is skipped.
    assert(!t2ProvisionalLine(4, 15, 64));
    assert(t2ProvisionalLine(4, 16, 64));
    assert(!t2ProvisionalLine(-8, 7, 64));
    assert(t2ProvisionalLine(-8, 8, 64));
    assert(t2ProvisionalLine(INT64_MIN, 1, 64));
    assert(!t2ProvisionalLine(0, 16, 64));
    T2Mean boundedMean(16);
    assert(!boundedMean.add(UINT64_MAX));
    std::cout << "T2_ENGINE_PASS\n";
}
