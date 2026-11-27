"""Common TPC algorithm, controller and transport interfaces."""
from m5.objects.Prefetcher import BasePrefetcher, QueuedPrefetcher
from m5.params import *
from m5.SimObject import PyBindMethod, SimObject


class TPCComponent(BasePrefetcher):
    type = "TPCComponent"
    abstract = True
    cxx_class = "gem5::prefetch::TPCComponent"
    cxx_header = "mem/cache/prefetch/framework.hh"
    observe_levels = VectorParam.Int([1], "Demand/fill observation layers")
    prefetch_on_access = True
    prefetch_on_pf_hit = False


class FrameworkQueue(QueuedPrefetcher):
    type = "FrameworkQueue"
    cxx_class = "gem5::prefetch::FrameworkQueue"
    cxx_header = "mem/cache/prefetch/framework.hh"
    prefetch_on_access = True
    prefetch_on_pf_hit = False


class TPCController(BasePrefetcher):
    type = "TPCController"
    abstract = True
    cxx_class = "gem5::prefetch::TPCController"
    cxx_header = "mem/cache/prefetch/framework.hh"
    cxx_exports = [PyBindMethod("bindCache"), PyBindMethod("bindInstructionCache")]
    components = VectorParam.TPCComponent([], "One component per enabled source")
    routes = VectorParam.FrameworkQueue([], "L1D, L2, L3 transport queues")
    retain_retired_on_branch_squash = Param.Bool(False, "Retain retired P1 state on branch misprediction")
    prefetch_on_access = True
    prefetch_on_pf_hit = False

    def bindHierarchy(self, caches, instruction_cache=None):
        self._hierarchy = list(caches)
        self._instruction_cache = instruction_cache
        sources = {int(c.accounting_source) for c in self.components}
        # T2 needs issue/complete/branch facts as well as retirement ordering;
        # P1 needs committed register provenance. Bind both at the same hook.
        if sources & {1, 2}:
            if instruction_cache is None:
                raise ValueError("T2/P1 require a CPU-owned instruction cache")
            cpu = instruction_cache.get_parent()
            if cpu is None or not hasattr(cpu, "p1_controller"):
                raise ValueError("T2/P1 require an O3 CPU-owned instruction cache")
            cpu.p1_controller = self
            if 1 in sources:
                if hasattr(cpu, "tpc_adapter"):
                    if cpu.tpc_adapter.controller is not self:
                        raise ValueError("CPU already has another TPC controller")
                else:
                    cpu.tpc_adapter = TPCCPUAdapter(
                        cpu=cpu, controller=self, branch_predictor=cpu.branchPred
                    )
            # T2 can translate its exact producer Request asynchronously, then
            # hand it to P1 and submit the PA with its saved T2 capability.
            for component in self.components:
                if int(component.accounting_source) == 1 and cpu.mmu not in component._mmus:
                    component.registerMMU(cpu.mmu)

    def regProbeListeners(self):
        if self._instruction_cache is not None:
            self.getCCObject().bindInstructionCache(self._instruction_cache.getCCObject())
        for level, cache in enumerate(self._hierarchy, 1):
            self.getCCObject().bindCache(level, cache.getCCObject())
        super().regProbeListeners()



class C1Prefetcher(TPCComponent):
    type = "C1Prefetcher"
    cxx_class = "gem5::prefetch::C1Prefetcher"
    cxx_header = "mem/cache/prefetch/c1.hh"
    accounting_source = 3
    trace = Param.Bool(False, "Log spatial candidate addresses")
    filter_l1_resident = Param.Bool(False, "Skip candidates already resident in L1D")
    region_lines = Param.Unsigned(16, "Cache lines per region")
    rm_entries = Param.Unsigned(16, "LRU region monitor entries")
    im_entries = Param.Unsigned(16, "Non-replacing instruction monitor entries")
    dense_lines = Param.Unsigned(6, "Dense region has strictly more distinct lines")
    training_regions = Param.Unsigned(4, "Evicted region samples before classification")


class DivisionOfLaborController(TPCController):
    type = "DivisionOfLaborController"
    cxx_class = "gem5::prefetch::DivisionOfLaborController"
    cxx_header = "mem/cache/prefetch/c1.hh"
    mode = Param.String("TPC", "Enabled combination: C, T, TP, TPC")


class T2Prefetcher(TPCComponent):
    type = "T2Prefetcher"
    cxx_class = "gem5::prefetch::T2Prefetcher"
    cxx_header = "mem/cache/prefetch/t2.hh"
    accounting_source = 1
    sit_entries = Param.Unsigned(32, "Finite stride identifier table")
    retain_loop_training = Param.Bool(False, "Retain stride training across loop switches")
    nlpct_entries = Param.Unsigned(16, "Table II capacity; prose instead says 20")
    confirm_deltas = Param.Unsigned(16, "Consecutive equal delta samples")
    reject_changes = Param.Unsigned(4, "Consecutive changing delta samples")
    provisional_deltas = Param.Unsigned(4, "Early observation prefetch threshold")
    timing_window = Param.Unsigned(16, "Arithmetic mean window in samples")
    period_cap_cycles = Param.Unsigned(0, "Diagnostic loop period cap in cycles; zero disables")
    target_trace_interval = Param.Unsigned(0, "Sample target updates in logs; zero disables")
    margin_cycles = Param.Unsigned(0, "AMAT margin in component cycles")
    latency_mode = Param.String("service", "service: full L1 read-miss service; demand: legacy residual CPU wait")
    max_distance = Param.Unsigned(64, "Maximum base lookahead iterations")
    max_pending = Param.Unsigned(8192, "Bounded dynamic-load join capacity")
    provisional_per_cycle = Param.Unsigned(1, "Provisional scheduling budget")
    provisional_queue_limit = Param.Unsigned(8, "Suppress early traffic at this L1 route occupancy")
    trace = Param.Bool(False, "Log recognition and candidate events")


class TPCCPUAdapter(SimObject):
    type = "TPCCPUAdapter"
    cxx_class = "gem5::prefetch::TPCCPUAdapter"
    cxx_header = "mem/cache/prefetch/tpc_cpu_adapter.hh"
    cpu = Param.BaseCPU("O3 CPU providing typed probes")
    controller = Param.TPCController("Shared TPC event/request owner")
    branch_predictor = Param.BranchPredictor("Fetch-stage RAS context")
    max_inflight = Param.Unsigned(8192, "Fail instead of dropping live fetch context")

class P1Prefetcher(TPCComponent):
    type = "P1Prefetcher"
    cxx_class = "gem5::prefetch::P1Prefetcher"
    cxx_header = "mem/cache/prefetch/p1.hh"
    accounting_source = 2
    consistent_observations = Param.Unsigned(4, "Equal offset samples")
    relation_entries = Param.Unsigned(8, "Bounded producer/dependent relations")
    stream_entries = Param.Unsigned(32, "T2 stream subscriptions")
    pending_values = Param.Unsigned(32, "Bounded returned/pending value work")
    computation_latency = Param.Cycles(1, "Pointer addition latency")
    value_timeout = Param.Latency("1us", "Expire missing/obsolete producer work")
    trace = Param.Bool(False, "Log dynamic pairs and dependent candidates")
