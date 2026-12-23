"""Run selected upstream FILE sections unchanged. No vendored PHP fixtures."""

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from formatted_tests import check_output
from harness import FLAGS, PHP, fixture_parts, read_fixture, run

ZEND_CASES = '''
ctor_promotion/bug79897 ctor_promotion/ctor_promotion_attributes
attributes/004_name_resolution attributes/006_filter attributes/017_closure_scope
attributes/027_trailing_comma_args attributes/034_target_values
ctor_promotion/ctor_promotion_basic ctor_promotion/ctor_promotion_by_ref
ctor_promotion/ctor_promotion_defaults ctor_promotion/ctor_promotion_trait
ctor_promotion/ctor_promotion_untyped_default
named_params/gh17216 named_params/bug80096
named_params/internal class_exists_basic interface_exists_basic
list/list_keyed_ArrayAccess list/list_keyed_non_literals
constants/dynamic_class_const_fetch_cache_slot constants/dynamic_class_const_fetch_const_expr
constants/dynamic_class_const_fetch_order
constexpr/new_static constexpr/new_anon_class constexpr/new_arg_unpack
constexpr/new_invalid_operation_in_arg constexpr/new_dynamic_class_name
new_without_parentheses/anonymous_class_access new_without_parentheses/garbage_collection
new_without_parentheses/new_class_vs_function_with_same_name new_without_parentheses/new_with_ctor_arguments_parentheses
new_without_parentheses/new_without_ctor_arguments_parentheses_static_property
constexpr/new_self_parent function_arguments/function_default_argument_cache property_hooks/array_access
gh418106144 oss_fuzz_434346548
foreach/bug34310 foreach/bug34467 foreach/bug34873 foreach/bug68215 foreach/foreach_by_ref_to_property
foreach/foreach_016 foreach/foreach_018
add_005 div_001 bug73998 gh20714 gc/gc_004 gc/gc_007
try/try_catch_finally_004 try/try_catch_finally_005 try/try_catch_finally_006 try/try_catch_finally_007
gh19839
named_params/assert first_class_callable/first_class_callable_assert pipe_operator/prec_005
numeric_strings/trailling_whitespaces
function_arguments/sensitive_parameter_value_keeps_object_alive
backtrace/bug70547 backtrace/bug28377 backtrace/bug69180-backtrace
property_hooks/gh18268 foreach/foreach_012
bug52939 bug69532 pipe_operator/call_prefer_by_ref call_user_functions/call_user_func_array_prefer_ref
dynamic_call/bug52940 named_params/call_user_func_array unexpected_ref_bug
dynamic_call/bug77877 assign_to_obj_002
magic_methods/bug19859 magic_methods/bug50394
magic_methods/interface_with_tostring magic_methods/stringable_trait magic_methods/stringable_automatic_implementation
call_user_functions/call_user_func_array_invalid_type
call_user_functions/call_user_func_array_array_slice_type
call_user_functions/call_user_func_array_array_slice_type_strict
bug39944 dynamic_call/bug69167
objects/objects_033
bug34879
foreach/foreach_011
assign_obj_to_ref_inference unset/bug81377 restrict_globals/globals_in_globals
restrict_globals/invalid_pass_by_ref restrict_globals/key_canonicalization
type_declarations/typed_properties_068 type_declarations/typed_properties_079
type_declarations/typed_properties_082 type_declarations/typed_properties_083
type_declarations/typed_properties_087 type_declarations/typed_properties_102
gh10168/assign_static_prop_ref gh10168/assign_static_prop_ref_with_prop_ref
gh10168/assign_static_prop_with_prop_ref gh10168/assign_static_untyped_prop_ref
gh10168/assign_static_untyped_prop_ref_with_prop_ref gh10168/assign_static_untyped_prop_with_prop_ref
assign_ref_error_var_handling assign_obj_ref_return assign_dim_ref_free
bw_or_assign_with_ref qm_assign_ref_unwrap_leak
array_literal_next_element_error
array_merge_recursive_next_key_overflow
generators/yield_precedence type_coercion/type_casts/cast_to_void_destructor
type_declarations/scalar_strict_declaration_placement_004 type_declarations/scalar_strict_declaration_placement_005
jump/jump01 jump/jump02 jump/jump03 jump/jump04 jump/jump05 jump/jump11
jump/jump14 jump/jump15 jump/jump16 jump/jump17 try/try_finally_018 try/try_finally_019
ArrayAccess/bug30346 ArrayAccess/bug33710 ArrayAccess/bug39297 ArrayAccess/bug64417 ArrayAccess/bug68896
ArrayAccess/bug78356
namespaces/ns_035 namespaces/ns_036
namespaces/bug47593 namespaces/bug48912 namespaces/gh11152
namespaces/namespace_first_stmt_nop namespaces/namespace_name_reserved_keywords
namespaces/ns_001 namespaces/ns_002 namespaces/ns_003 namespaces/ns_005 namespaces/ns_006
namespaces/ns_007 namespaces/ns_008 namespaces/ns_009 namespaces/ns_010 namespaces/ns_011
namespaces/ns_012 namespaces/ns_013 namespaces/ns_014 namespaces/ns_015 namespaces/ns_016
namespaces/ns_017 namespaces/ns_018 namespaces/ns_019 namespaces/ns_020 namespaces/ns_021
namespaces/ns_023 namespaces/ns_024 namespaces/ns_025 namespaces/ns_031 namespaces/ns_032
namespaces/ns_034 namespaces/ns_037 namespaces/ns_039 namespaces/ns_040 namespaces/ns_042
namespaces/ns_043 namespaces/ns_044 namespaces/ns_045 namespaces/ns_046 namespaces/ns_047
namespaces/ns_048 namespaces/ns_049 namespaces/ns_050 namespaces/ns_051 namespaces/ns_052
namespaces/ns_054 namespaces/ns_055 namespaces/ns_056 namespaces/ns_059
namespaces/ns_060 namespaces/ns_061 namespaces/ns_062
namespaces/ns_063 namespaces/ns_076 namespaces/ns_078 namespaces/ns_082 namespaces/ns_085
namespaces/ns_089 namespaces/ns_090 namespaces/ns_091 namespaces/ns_095
frameless_undefined_var
function_arguments/argument_count_incorrect_internal
function_arguments/argument_count_incorrect_internal_strict named_params/internal_variadics
magic_methods/bug39449 magic_methods/bug72813
generators/generator_method_by_ref return_types/never_covariance
gh18736 bug70117 pipe_operator_reference_context return_types/return_reference_separation
return_types/022 return_types/025 return_types/032 return_types/bug70557 return_types/never_allowed
return_types/never_disallowed5 return_types/rfc002 return_types/void_allowed
type_declarations/intersection_types/relative_types/relative_self_type_is_allow_when_compile_time_resolve
type_declarations/intersection_types/relative_types/relative_parent_type_is_allow_when_compile_time_resolve
bug79477 bug55305 type_declarations/typed_properties_086 foreach/foreach_shadowed_dyn_property
inheritance/bug53727
constants/bug41640 property_hooks/gh15456 get_class_vars/bug29505 get_class_vars/get_class_vars_001
get_class_vars/get_class_vars_003 get_class_vars/get_class_vars_004 get_class_vars/get_class_vars_005
get_class_vars/get_class_vars_006 get_class_vars/get_class_vars_007 get_class_vars/get_class_vars_typed_props
exit_finally_1 exit_finally_2 exit_finally_3 magic_methods/bug32429
exit/die_string_cast_exception exit/define_class_members_exit_die exit/exit_as_function
attributes/deprecated/class_constants/deprecated_constant_as_message_002 attributes/deprecated/class_constants/error_code_001
attributes/deprecated/constants/deprecated_constant_as_message_002 attributes/deprecated/constants/error_code
attributes/deprecated/functions/error_code_001
attributes/deprecated/functions/throwing_error_handler_002 attributes/deprecated/functions/throwing_error_handler_003
attributes/033_attribute_flags_type_is_not_validated_at_comp_time
attributes/nodiscard/error_code_001 attributes/nodiscard/suppress_assign
attributes/nodiscard/suppress_cast attributes/nodiscard/throwing_error_handler_001
attributes/override/gh12189_6
class_alias/class_alias_001 class_alias/class_alias_005 class_alias/class_alias_006
class_alias/class_alias_011 class_alias/class_alias_018
bug47054 traits/gh17214 get_class_methods/bug32296
inheritance/bug42211 inheritance/bug50810 magic_methods/bug77291 method_exists method_exists_002
property_exists property_exists_basic traits/property001 traits/bug65579 get_class_methods/bug43483
get_class_methods/get_class_methods_001 get_class_methods/get_class_methods_002 get_class_methods/get_class_methods_003
traits/bug55214 traits/bug75607a traits/gh10935
anon/008 bug42772
bug28442 bug30140 bug46308 bug78335 bug81626 gh10168/assign_static_untyped_prop inheritance/bug30451
lsb/lsb_001 lsb/lsb_002 lsb/lsb_019 lsb/lsb_020 lsb/lsb_024 magic_methods/bug51822 magic_methods/bug68652
property_hooks/parent_syntax symtable_cache_recursive_dtor type_declarations/typed_properties_023 type_declarations/typed_properties_080
bug64555 bug26010 bug40757 bug27798 bug71336 gh20177
variable_with_integer_name variable_with_boolean_name varvars_by_ref bug38211
global_with_side_effect_name global_to_string_exception bug35470
arg_unpack/internal
arg_unpack/basic arg_unpack/non_integer_keys arg_unpack/string_keys arg_unpack/traversable_throwing_exception
named_params/unknown_named_param generators/bug75786
arrow_functions/008 generators/basic_yield_from_proxying generators/bug69989_2 generators/bug70904 generators/bug70965
generators/bug71013 generators/bug71601 generators/bug78434 generators/bug79600 generators/bug79927 generators/bug80240
generators/dangling_send_target generators/multiple_yield_from_on_same_generator generators/recursive_yield_from
generators/repeated_yield_from_with_immediate_release generators/return_from_by_ref_generator generators/throw_into_yield_from_array
generators/yield_from_array generators/yield_from_chain_dtor_order generators/yield_from_greedy_parse generators/yield_from_iterator
generators/yield_from_iterator_agregate generators/yield_from_non_iterable generators/yield_from_valid_exception
try/bug71604 closures/bug70397 closures/closure_call_leak_with_exception
type_declarations/union_types/generator_return_multiple_classes
bug69892 double_to_string_64bit int_underflow_64bit type_declarations/typed_properties_061
type_declarations/typed_properties_044 type_declarations/typed_properties_062 type_declarations/typed_properties_063
type_declarations/typed_properties_075 type_declarations/typed_properties_078
in-de-crement/decrement_001_64bit in-de-crement/increment_001_64bit
array_unpack/already_occupied array_unpack/basic array_unpack/classes array_unpack/non_integer_keys array_unpack/string_keys
generators/bug71980 generators/bug74606 generators/get_return_errors
generators/aborted_yield_during_nested_fcalls generators/aborted_yield_during_new generators/aborted_yield_during_switch
generators/auto_incrementing_keys generators/bug68775 generators/bug69989_1 generators/bug72373 generators/bug72523
generators/bug74157 generators/bug74840 generators/bug76946 generators/clone generators/dynamic_call generators/dynamic_properties
generators/errors/count_error generators/errors/resume_running_generator_error_002 generators/fibonacci
generators/finally/finally_ran_on_close generators/finally/return_return generators/finally/return_yield generators/finally/yield_return
weakrefs/weakrefs_002 weakrefs/weakrefs_debug_dump
gc/bug78999 gc/gc_042 weakrefs/weakmap_weakness
weakrefs/gh10043-006 weakrefs/gh10043-009 weakrefs/gh10043-010 weakrefs/gh10043-011
weakrefs/gh10043-012 weakrefs/gh10043-014 weakrefs/gh10043-015 weakrefs/gh10043-016
weakrefs/weakmap_basic_map_behavior weakrefs/weakmap_multiple_weakrefs weakrefs/weakmap_nested weakrefs/weakmap_object_reference
generators/func_get_args generators/gc_order generators/generator_closure generators/generator_closure_unused
generators/gc_with_iterator_in_foreach generators/gc_with_root_parent_mismatch
generators/gh9750-001 generators/gh9750-002 generators/gh9750-003 generators/gh9750-004 generators/gh9750-005
generators/gh9750-006 generators/gh9750-007 generators/gh9750-009 generators/gh9750-010 generators/gh9750-011
generators/generator_closure_with_this generators/generator_method generators/generator_return_return_type
generators/generator_returns_generator generators/generator_send generators/generator_throwing_exception
generators/generator_trampoline generators/generator_with_keys generators/get_return generators/get_return_and_finally
generators/get_return_types generators/gh11028_1 generators/gh11028_3 generators/gh9752 generators/nested_method_calls
generators/no_foreach_var_leaks generators/send_after_close generators/unused_return_value generators/xrange
generators/yield_array_key generators/yield_array_offset_by_ref generators/yield_by_reference generators/yield_during_function_call
generators/yield_during_method_call generators/yield_in_finally_cleanup generators/yield_without_value
bug71154 inheritance/bug60161 foreach/foreach_empty_loop_leak
bug26229 bug32674 bug32993 bug49269 exceptions/bug30725 foreach/foreach_003
bug23104 bug37715 bug38808 bug40509 bug41372 bug73753 gh13178_4
foreach/bug40705 foreach/foreach_014 foreach/foreach_015
bug80184 bug69758 xor_001 xor_002 xor_003
magic_methods/bug54372 magic_methods/class_toString_concat_non_interned_with_itself
in-de-crement/decrement_diagnostic_change_type in-de-crement/incdec_bool_exception
in-de-crement/incdec_ref_property in-de-crement/incdec_strings_exception in-de-crement/incdec_undef
in-de-crement/increment_diagnostic_change_type in-de-crement/object_cannot_incdec in-de-crement/object_cannot_incdec_use_result_op
in-de-crement/oss-fuzz-60709_globals_unset_after_undef_warning
in-de-crement/oss-fuzz-61469_postdec_dynamic_property_unset_error_handler
in-de-crement/oss-fuzz-61469_postinc_dynamic_property_unset_error_handler
in-de-crement/oss-fuzz-61469_predec_dynamic_property_unset_error_handler
in-de-crement/oss-fuzz-61865_binop_declared_property_unset_error_handler
in-de-crement/oss-fuzz-61865_postdec_declared_property_unset_error_handler
in-de-crement/oss-fuzz-61865_postinc_declared_property_unset_error_handler
in-de-crement/oss-fuzz-61865_predec_declared_property_unset_error_handler
in-de-crement/oss-fuzz-61865_preinc_declared_property_unset_error_handler
in-de-crement/oss-fuzz-62294_globals_unset_after_string_warning in-de-crement/post_inc_without_use
in-de-crement/unset_globals_in_error_handler in-de-crement/unset_object_property_in_error_handler
pow_array_leak pow_ref
static_variables/static_variable static_variables/static_variable_func_call static_variables/static_variable_in_private_method
static_variables/static_variable_in_private_trait_method static_variables/static_variables_destructor
static_variables/static_variables_global static_variables/static_variables_global_2 static_variables/static_variables_recursive
static_variables/static_variables_throwing_initializer static_variables/static_variables_traits
traits/language013
numeric_literal_separator/numeric_literal_separator_001
array_addition_not_commutative array_unpack/gh19303 array_unpack/ref1
array_unpack/unpack_string_keys_compile_time array_unpack_string_keys
array_with_refs_identical assign_to_var_001 assign_to_var_002 bug33282 bug35163
bug55135 bug67985 bug69376 bug69376_2 bug69893 bug71539 bug71539_2 bug71539_3
bug71539_4 bug71539_5 bug72543_1 bug79364 constants/line_const_in_array
foreach/foreach_reference unset/bug34518 unset/unset_cv08 unset/unset_cv11
array_append_by_reference assign_dim_op_same_var bug30407 bug38469 bug44913 bug80255
foreach/bug35106 foreach/foreach gh11171 gh13178_1 gh13178_2 gh13178_5
bug69891 bug80404 numeric_strings/explicit_cast_leading_numeric_must_work
type_coercion/float_to_int/negative_zero_check
type_coercion/settype/settype_array_nan_with_error_handler type_coercion/settype/settype_array_nan_with_error_handler2
type_coercion/settype/settype_bool_nan_with_error_handler type_coercion/settype/settype_bool_nan_with_error_handler2
type_coercion/settype/settype_int_nan_with_error_handler type_coercion/settype/settype_int_nan_with_error_handler2
type_coercion/settype/settype_null_nan_with_error_handler type_coercion/settype/settype_null_nan_with_error_handler2
type_coercion/settype/settype_object_nan_with_error_handler type_coercion/settype/settype_object_nan_with_error_handler2
type_coercion/settype/settype_string_nan_with_error_handler
enum/enum-in-var-export type_coercion/nan_comp_op try/bug72188
bug78271 nullable_types/array nullable_types/float nullable_types/int nullable_types/string
type_declarations/default_boolean_hint_values type_declarations/scalar_float_with_integer_default_weak
type_declarations/scalar_float_with_integer_default_strict type_declarations/scalar_weak_reference
bug21888 prototype_range bug79155 object-null object_property_ref_incdec
inheritance/bug72496 inheritance/bug22725 inheritance/bug33277 objects/objects_010
inheritance/bug48215 inheritance/bug70997 inheritance/grandparent_prototype
clone/bug27268 clone/bug42817 clone/bug42818 clone/bug68262 clone/bug69996
clone/clone_001 clone/clone_002 clone/clone_with_005 clone/clone_with_006 clone/clone_with_011
type_declarations/typed_properties_011 type_declarations/typed_properties_016
type_declarations/typed_properties_027 type_declarations/typed_properties_028
type_declarations/typed_properties_031 type_declarations/typed_properties_041
type_declarations/typed_properties_042 type_declarations/typed_properties_088
type_declarations/typed_properties_090 type_declarations/typed_properties_092
type_declarations/typed_properties_099
inheritance/bug41961 inheritance/bug43703 inheritance/bug61761 inheritance/bug62956
inheritance/bug63816 inheritance/bug80126 inheritance/bug80126_2
traits/abstract_method_2 traits/abstract_method_4 traits/abstract_method_7 traits/abstract_method_8
traits/bug55137 traits/bug60217a traits/bug60536_004 traits/bug60536_005 traits/bug62892 traits/bug64070
traits/bug65419 traits/bug65576a traits/bug65576b traits/bug69174 traits/bug76773 traits/bug77966
traits/bug78787 traits/bug80055 traits/gh14009_003 traits/gh14009_005 traits/gh14480
traits/gh15753 traits/gh17959 traits/gh18295 traits/interface_001 traits/language020 traits/property006
traits/property007 traits/property008 traits/property009 traits/trait_constant_001
traits/trait_constant_002 traits/trait_exists_001 traits/trait_exists_003
traits/get_declared_traits_004
traits/gh16198_2 traits/methods_001 traits/methods_003
magic_methods/bug24635 magic_methods/bug36006 magic_methods/bug36759 magic_methods/bug37707
magic_methods/bug52879 magic_methods/bug53826 magic_methods/bug61782 magic_methods/bug69025
magic_methods/bug74862 magic_methods/bug74862_2 magic_methods/bug75420.3 magic_methods/bug75420.6
magic_methods/bug75420.8 magic_methods/magic_get_destroy_object
magic_methods/bug26166 magic_methods/bug29368 magic_methods/bug29368_1 magic_methods/bug29368_3
magic_methods/bug38234 magic_methods/bug43175 traits/flattening001 traits/gh14009_001 traits/gh14009_004
exceptions/bug26698 exceptions/bug30161 exceptions/bug30707 exceptions/bug33802 exceptions/bug47771
exceptions/bug70012 exceptions/exception_during_property_assign_op
exceptions/exception_handler/exception_handler_001 exceptions/exception_handler/exception_handler_005
exceptions/exception_handler/exception_handler_006 exceptions/gh10695_1 exceptions/gh10695_5
exceptions/gh10695_7 exceptions/gh13446_1 exceptions/gh13446_3 exceptions/gh13446_4
try/bug70228_2 try/bug70228_3 try/bug70228_4 try/bug72213 try/bug72215 try/bug72215_1
try/bug72215_2 try/bug72215_3 try/bug72216 try/bug72629 try/bug73337 try/catch_002 try/catch_003
try/catch_004 try/catch_finally_002 try/catch_finally_003 try/catch_finally_004 try/catch_finally_006
try/catch_novar_1 try/try_finally_002 try/try_finally_010 try/try_finally_013 try/try_finally_014
try/try_finally_015 try/try_finally_020 try/try_finally_021
exceptions/bug32226 exceptions/exception_handler/exception_handler_003 exceptions/gh13446_2
inheritance/unused_shared_static_variables traits/bug55825 traits/language012
magic_methods/bug30889 magic_methods/bug38146 magic_methods/bug47801 magic_methods/bug69212
magic_methods/bug77613 magic_methods/bug80045 arrow_functions/001 arrow_functions/004
first_class_callable/constexpr/default_args
first_class_callable/constexpr/error_static_call_trait_method_002
first_class_callable/first_class_callable_005 first_class_callable/first_class_callable_errors
first_class_callable/first_class_callable_refs first_class_callable/first_class_callable_016
closures/bug52060 closures/bug54367 closures/bug77627
closures/closure_014 closures/closure_030 closures/closure_031 closures/closure_060
closures/closure_067 closures/closure_068 arrow_functions/005 bug75474
object_types/return_type_reflection return_types/never_reflected magic_methods/bug29368_2
closures/closure_from_callable_reflection object_types/type_hint_reflection
magic_methods/trampoline_closure_named_arguments
closures/closure_from_callable_gc closures/fake_closure_in_internal_func_leaks closures/gh19653_1
closures/bug53958 closures/bug54358 closures/bug70987 closures/bug78689
closures/closure_001 closures/closure_002 closures/closure_003 closures/closure_006
closures/closure_007 closures/closure_009 closures/closure_010 closures/closure_011
closures/closure_013 closures/closure_015 closures/closure_016 closures/closure_017 closures/closure_021
is_callable_trampoline_uaf
closures/closure_write_prop temporary_cleaning/temporary_cleaning_012
closures/closure_const_expr/default_args
closures/closure_compare
closures/closure_024 closures/closure_028 closures/closure_029 closures/closure_036
closures/closure_037 closures/closure_045 closures/closure_049 closures/closure_050
closures/closure_051 closures/closure_052 closures/closure_053 closures/closure_054
closures/closure_055 closures/closure_056 closures/closure_bindTo_preserves_used_variables
closures/closure_bug66622 closures/closure_call_bind closures/closure_extra_args
closures/closure_from_callable_lsb closures/closure_from_callable_non_static_statically
closures/closure_get_current closures/closure_invoke_case_insensitive closures/closure_use_trailing_comma
closures/closure_058 closures/gh8083 inheritance/bug63468
first_class_callable/first_class_callable_014 first_class_callable/first_class_callable_dynamic
first_class_callable/first_class_callable_optimization first_class_callable/gh18062
closures/closure_004 ternary_operator_basic ternary_associativity
match/001 match/002 match/003 match/004 match/005 match/008 match/011 match/012
match/017 match/023 match/024 match/039 match/040 match/041 match/043 match/044
coalesce/bug69889 coalesce/bug81684 coalesce/coalesce_assign_optimization
coalesce/assign_coalesce_001 coalesce/assign_coalesce_002 coalesce/assign_coalesce_003 coalesce/assign_coalesce_008
list/bug27598 list/bug40899 list/bug65969 list/bug72395 list/destruct_null
list/bug71030 list/bug73663 list/list_destructuring_to_special_variables
list/list_keyed_evaluation_order_3 list/list_reference_007 list/list_reference_009
list/gh11320_1 list/gh11320_2 list/list_001 list/list_002 list/list_004 list/list_keyed
list/list_keyed_evaluation_order_2 list/list_keyed_trailing_comma list/list_mixed_nested_keyed_unkeyed
list/list_reference_001 list/list_reference_004 list/list_reference_008 list/list_self_assign
nullsafe_operator/002 nullsafe_operator/011 nullsafe_operator/012 nullsafe_operator/014
nullsafe_operator/016 nullsafe_operator/027 nullsafe_operator/028 nullsafe_operator/030
nullsafe_operator/032 nullsafe_operator/040 nullsafe_operator/bug81216
nullsafe_operator/035 nullsafe_operator/036 nullsafe_operator/039 nullsafe_operator/bug81216_2
nullsafe_operator/constant_propagation nullsafe_operator/gh8661
magic_methods/bug75420.4 magic_methods/bug75420.7
try/bug70228 try/bug70228_5 try/bug70228_6 try/bug70228_7
switch/bug26281 switch/bug26696 switch/bug26801 switch/bug38623 switch/bug71756
switch/bug72508 switch/bug80046 switch/switch_on_numeric_strings match/gh11134 try/bug70228_8
class_name/bug66811 class_name/class_on_object offsets/null_offset_dep_promoted
closures/closure_array_key_error closures/closure_array_offset_error nullsafe_operator/037
illegal_offset_unset_isset_empty init_array_illegal_offset_type str_offset_005 str_offset_008
magic_methods/bug32596 magic_methods/bug44899_2 magic_methods/bug77339 magic_methods/call_static
switch/bug71914 inheritance/bug66286 inheritance/update_consts_shadowed_private_prop
exceptions/gh10695_2 match/045 try/catch_finally_001 traits/bug74922c traits/bug76539
constants/018 constants/bug24699 constants/bug30702 constants/bug33732 constants/bug41633_1
constants/halt_compiler/bug48930 constants/halt_compiler/halt01 constants/halt_compiler/halt_compiler1
constants/bug42820 constants/constants_003 constants/constants_009 constants/defined_fn_no_ns_fallback
constants/bug41633_4 constants/bug44827 constants/bug49472 constants/bug51791 constants/bug69676
constants/bug69676_2 constants/bug69676_3 constants/bug76754 constants/constants_005 constants/constants_007
constants/final_constants/final_const10 constants/final_constants/final_const4 constants/final_constants/final_const7
constants/final_constants/final_const9 constants/selfParent_001 constants/selfParent_002
switch/bug29944 function_exists_basic func_get_arg_invalid func_get_args
indirect_function_call/indirect_method_call_001 indirect_function_call/indirect_method_call_003
call_user_functions/bug43426 call_user_functions/call_user_func_closure_from_static_method
variadic/basic variadic/bug67938 variadic/by_ref variadic/closure_invoke variadic/optional_params
variadic/removing_parameter_error variadic/variadic_implements_non_variadic
exceptions/exception_getters_with_ref_props traits/no_static_arg_binding
variadic/legal_variadic_override magic_methods/magic_methods_021 inheritance/bug80391
type_coercion/float_to_int/union_int_string_type_arg_promote_exception
type_declarations/union_types/inheritance type_declarations/union_types/legal_default_values
type_declarations/union_types/null_false_union type_declarations/union_types/standalone_null
type_declarations/union_types/standalone_nullable_false type_declarations/union_types/variance/valid
bitwise_not_precision_exception type_coercion/float_to_int/no_warning_compatible_float_literals
type_coercion/float_to_int/no_warning_compatible_string_float_literals
type_coercion/float_to_int/no_warnings_compatible_float_literals_assignment_ops
type_coercion/float_to_int/no_warnings_compatible_float_vars
type_coercion/float_to_int/no_warnings_compatible_string_float_vars
pipe_operator/complex_ordering pipe_operator/compound_userland_calls pipe_operator/function_not_found
pipe_operator/mixed_callable_call pipe_operator/optional_parameters pipe_operator/prec_002
pipe_operator/precedence_addition pipe_operator/precedence_coalesce pipe_operator/precedence_ternary
pipe_operator/simple_builtin_call pipe_operator/simple_userland_call pipe_operator/void_return
pipe_operator/wrapped_chains
bug68163 bug71539_1 bug80194 object_array_cast gc/gc_044 zend_operators nullsafe_operator/038
try/try_finally_012 foreach/bug33171 foreach/bug37046 foreach/bug39825 foreach/bug39990
foreach/bug41929 foreach/foreach_005 foreach/foreach_006 foreach/foreach_007 foreach/foreach_008
foreach/foreach_009 foreach/foreach_010 foreach/foreach_list_001 foreach/foreach_list_keyed
foreach/foreach_unset_globals
arg_unpack/by_ref arg_unpack/by_ref_separation arg_unpack/dynamic arg_unpack/invalid_type
arg_unpack/many_args arg_unpack/method arg_unpack/new variadic/bug80049 closures/bug80929
named_params/__invoke named_params/basic named_params/cannot_pass_by_ref named_params/ctor_extra_named_args
named_params/__call named_params/missing_param named_params/runtime_cache_init named_params/references
named_params/duplicate_param named_params/func_get_args named_params/reserved
named_params/unpack_and_named_1 named_params/variadic
anon/002 anon/009 anon/010 anon/012 anon/013 anon/014 anon/015 anon/016 exceptions/bug73338
nullable_types/contravariant_nullable_param_succeeds nullable_types/covariant_nullable_return_succeds
nullable_types/invariant_param_and_return_succeeds
type_declarations/intersection_types/added_interface_intersection_type
type_declarations/intersection_types/parsing_comment type_declarations/intersection_types/redundant_types/inheritence
type_declarations/intersection_types/variance/valid2 type_declarations/intersection_types/variance/valid3
type_declarations/intersection_types/variance/valid4 type_declarations/intersection_types/variance/valid5
type_declarations/intersection_types/variance/valid6 type_declarations/intersection_types/variance/valid7
type_declarations/intersection_types/variance/valid8 type_declarations/dnf_types/redundant_types/inheritence
type_declarations/dnf_types/variance/valid2 type_declarations/dnf_types/variance/valid4
type_declarations/dnf_types/variance/valid5 type_declarations/dnf_types/variance/valid6
type_declarations/dnf_types/variance/valid7 type_declarations/dnf_types/variance/valid8
assign_typed_ref_result write_property_ref_overwrite_return type_declarations/intersection_types/typed_reference
type_declarations/union_types/prop_ref_assign type_declarations/union_types/incdec_prop
type_declarations/typed_properties_010 type_declarations/typed_properties_012
type_declarations/typed_properties_018 type_declarations/typed_properties_019 type_declarations/typed_properties_020
type_declarations/typed_properties_036 type_declarations/typed_properties_045
type_declarations/typed_properties_047 type_declarations/typed_properties_048
type_declarations/typed_properties_050 type_declarations/typed_properties_056
type_declarations/typed_properties_057 type_declarations/typed_properties_059
type_declarations/typed_properties_066 type_declarations/typed_properties_071
type_declarations/typed_properties_077 type_declarations/typed_properties_081
type_declarations/typed_properties_096 type_declarations/typed_properties_098
type_declarations/typed_properties_100 type_declarations/typed_properties_104
type_declarations/typed_properties_106 type_declarations/typed_properties_cache_slot_opt
type_declarations/typed_properties_failed_assign_is_not_init type_declarations/typed_properties_reference_coercion_leak
type_declarations/typed_properties_009 type_declarations/typed_properties_021 type_declarations/typed_properties_051
type_declarations/typed_properties_058 type_declarations/typed_properties_072 type_declarations/typed_properties_093
type_declarations/typed_properties_magic_set magic_methods/bug75420 magic_methods/bug75420.1 magic_methods/bug75420.2
constants/final_constants/final_const1 constants/final_constants/final_const6 constants/final_constants/final_const13
traits/gh16198 type_declarations/callable/callable_variance_closure type_declarations/parent_is_not_proto
type_declarations/variance/parent_in_class_success type_declarations/variance/static_variance_success
type_declarations/variance/stringable type_declarations/typed_class_constants_diamond_error1
type_declarations/typed_class_constants_inheritance_success1 type_declarations/typed_class_constants_inheritance_success3
type_declarations/typed_class_constants_type_error12 type_declarations/typed_class_constants_type_error2
type_declarations/typed_class_constants_type_error3 type_declarations/typed_class_constants_type_error7
type_declarations/typed_class_constants_type_error8 type_declarations/typed_class_constants_type_error9
type_declarations/typed_class_constants_type_success1
enum/__call enum/__callStatic enum/__class__ enum/__function__ enum/__invoke enum/__method__
enum/backed-cases-int enum/backed-cases-string enum/backed-duplicate-int
enum/backed-duplicate-string enum/backed-from-invalid-int enum/backed-from-invalid-string
enum/backed-from-invalid-type enum/backed-from enum/backed-implements-multiple
enum/backed-implements enum/backed-int enum/backed-mismatch enum/backed-negative-int
enum/backed-string enum/backed-tryFrom enum/basic-methods enum/comparison enum/value-property-type
enum/constant-aliases enum/constants enum/default-parameter enum/empty-from
enum/enum-as-constant enum/enum-in-constant enum/enum-in-static-var enum/gh16954 enum/gh7821
enum/gh8176 enum/gh8418 enum/implements enum/instanceof enum/keyword-whitespace enum/no-clone
enum/gh9775_1 enum/gh9775_2
enum/no-pass-properties-by-ref enum/no-return-properties-by-ref enum/no-unset-propertes
enum/no-write-properties-cache-slot enum/no-write-properties-through-references
enum/no-write-properties enum/print_r enum/serialization-round-trip enum/static-methods enum/traits-constants
enum/traits-no-cases-method enum/traits enum/unit-cases enum/var_dump-nested
enum/unserialize enum/var_dump-reference
traits/bug70958 type_declarations/typed_class_constants_inheritance_success4
type_declarations/typed_class_constants_inheritance_success5
type_declarations/typed_class_constants_type_error11 type_declarations/typed_class_constants_type_success3
readonly_props/array_append_initialization readonly_props/by_ref_foreach readonly_props/gh7942
readonly_props/magic_get_set readonly_props/promotion readonly_props/readonly_assign_no_sideeffect
readonly_props/readonly_clone_error2 readonly_props/readonly_clone_error3 readonly_props/readonly_clone_error4
readonly_props/readonly_clone_error5 readonly_props/readonly_clone_error7 readonly_props/readonly_modification
readonly_props/serialization readonly_classes/readonly_class_unserialize_error
readonly_props/readonly_trait_match readonly_props/unset readonly_props/variation readonly_props/variation_nested
readonly_props/visibility_change readonly_classes/gh10377 readonly_classes/gh9285_success
readonly_classes/readonly_class_dynamic_property readonly_classes/readonly_class_inheritance_success
readonly_classes/readonly_class_property1 readonly_classes/readonly_class_property2
readonly_props/public_set_non_readonly
asymmetric_visibility/__set asymmetric_visibility/__unset asymmetric_visibility/bug003
asymmetric_visibility/cpp_private asymmetric_visibility/cpp_protected
asymmetric_visibility/decrease_scope_private_private asymmetric_visibility/decrease_scope_protected_protected
asymmetric_visibility/dim_add asymmetric_visibility/nested_write asymmetric_visibility/object_reference
asymmetric_visibility/override_protected_public asymmetric_visibility/private asymmetric_visibility/protected
asymmetric_visibility/reference asymmetric_visibility/reference_2 asymmetric_visibility/scope_rebinding
asymmetric_visibility/unset asymmetric_visibility/variation asymmetric_visibility/variation_nested
property_hooks/backed_implicit_get property_hooks/backed_implicit_set property_hooks/backing_value_simple
property_hooks/default_on_hooks property_hooks/explicit_set_value_parameter property_hooks/field_assign
property_hooks/field_guard property_hooks/get property_hooks/get_by_ref property_hooks/get_by_ref_auto
property_hooks/get_type_check property_hooks/gh15644 property_hooks/gh16040 property_hooks/indirect_modification
property_hooks/inheritance property_hooks/magic_consts property_hooks/magic_interaction
property_hooks/object_in_hook
property_hooks/magic_method_from_hooked property_hooks/no_default_value_untyped_001
property_hooks/no_default_value_untyped_002 property_hooks/oss-fuzz-391975641 property_hooks/override_add_get
property_hooks/override_add_get_contravariant property_hooks/override_add_set property_hooks/override_add_set_covariant
property_hooks/override_by_plain_prop property_hooks/override_default_value property_hooks/override_implicit_with_explicit
property_hooks/override_plain_set property_hooks/private_override property_hooks/property_access_within_closure
property_hooks/property_const property_hooks/property_const_nested property_hooks/protected_to_public
property_hooks/recursion property_hooks/set property_hooks/set_shorthand property_hooks/set_value_parameter_type_variance_006
property_hooks/static_variables property_hooks/syntax property_hooks/type_compatibility property_hooks/unset
property_hooks/update_constants_virtual_prop property_hooks/var_property
property_hooks/bug005 property_hooks/default_value_inheritance property_hooks/oss_fuzz_403308724
property_hooks/parent_get property_hooks/parent_get_ci property_hooks/parent_get_in_class_with_no_parent
property_hooks/parent_get_plain property_hooks/parent_get_plain_typed_uninitialized
property_hooks/parent_get_plain_untyped_uninitialized property_hooks/parent_get_plain_zpp
property_hooks/parent_get_undefined_property property_hooks/parent_set property_hooks/parent_set_plain
property_hooks/parent_set_plain_zpp property_hooks/parent_superfluous_args property_hooks/parent_wrong_property_info
property_hooks/override_attribute_backed property_hooks/override_attribute_plain property_hooks/override_attribute_virtual
property_hooks/bug001 property_hooks/bug002 property_hooks/direct_hook_call property_hooks/gh15240 property_hooks/hooked_with_magic_method
property_hooks/property_promotion property_hooks/trait_scope property_hooks/traits magic_methods/bug80037
property_hooks/abstract_hook property_hooks/abstract_prop_hooks property_hooks/abstract_prop_plain property_hooks/bug006
property_hooks/get_by_ref_implemented_by_plain property_hooks/gh19548 property_hooks/gh19548_002
property_hooks/interface_get_by_ref_backed property_hooks/interface_get_by_ref_plain
property_hooks/interface_get_only_readonly property_hooks/invalid_abstract
property_hooks/gh19044-1 property_hooks/gh19044-2 property_hooks/gh19044-3 property_hooks/gh19044-4
property_hooks/gh19044-5 property_hooks/gh19044-6 property_hooks/gh19044-8 asymmetric_visibility/gh19044
property_hooks/final_prop_final_hook property_hooks/final_prop_promoted_5
property_hooks/foreach_002 property_hooks/foreach_val_to_ref property_hooks/get_by_ref_virtual
property_hooks/interface_get_by_ref_virtual property_hooks/interface_get_value_as_ref
property_hooks/plain_to_hook foreach/bug76800 concat/bug32833 concat/bug68118 concat/bug79836_3 concat/concat_002
foreach/foreach_temp_array_expr_with_refs magic_methods/class_toString_concat_with_itself
heredoc_nowdoc/bug36037 heredoc_nowdoc/bug44830 heredoc_nowdoc/bug76439 heredoc_nowdoc/flexible-heredoc-nowdoc-lineno
heredoc_nowdoc/heredoc_015 heredoc_nowdoc/heredoc_016 heredoc_nowdoc/nowdoc_015 heredoc_nowdoc/nowdoc_016 heredoc_nowdoc/nowdoc_017
enum/backed-string-heredoc
'''.split()


def mismatch(name, source, expected=None):
    reference = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
    actual = run(['./php_blood', '--php'], source)
    if expected is not None and reference != (0, expected, b''):
        raise SystemExit(f'{name}: reference disagrees with upstream EXPECT: {reference!r}')
    if reference[0] != 0 or actual != reference:
        return f'{name}: PHP {reference!r}, Blood {actual!r}'


def compare_source(name, source, expected=None):
    if error := mismatch(name, source, expected):
        raise SystemExit(error)
    print('PASS', name)


def check_loop_exits():
    loops = [('while ($i < $n) { $i++;', ''), ('for (; $i < $n;) { ++$i;', ''),
             ('do { $i++;', 'while ($i < $n);')]
    predicates = ['$i % 2 === 0', '$i < 2 || $i > 4', '$i && $i !== 3', '!$i']
    actions = ['break;', 'continue;', 'return $i;', '$x += 10;']
    cases = product([-3, 0, 2, 5], [0, 2, 4, 8], loops, predicates, actions)
    for number, (start, end, (loop, tail), predicate, action) in enumerate(cases, 1):
        source = f'''<?php
            function go(&$i, $n) {{
                $x = 0;
                {loop} if ({predicate}) {{ {action} }} $x += $i; }} {tail}
                return $x;
            }}
            $i = {start}; var_dump(go($i, {end}), $i);'''
        if error := mismatch(f'loop-{number}', source.encode()):
            raise SystemExit(f'{error}\n{source}')
    print(f'{number} loop exit comparisons passed')


def check_switches():
    subjects = ['null', 'false', 'true', '0', '1', '2', '3', "'01'", "'2'", "'2e0'", "'abc'", '[]']
    actions = ['', 'break;', 'continue 2;', 'break 2;']
    for number, (value, position, action) in enumerate(product(subjects, range(4), actions), 1):
        labels = ["case mark(1): echo 'a'; " + action, "case mark(2): echo 'b'; break;"]
        if position < 3:
            labels.insert(position, "default: echo 'd';")
        source = f'''<?php
            function mark($n) {{ echo $n; return $n; }}
            for ($i = 0; $i < 2; $i++) {{
                try {{ switch ({value}) {{ {' '.join(labels)} }} echo 'z'; }}
                finally {{ echo 'f'; }}
            }} echo $i;'''.encode()
        if error := mismatch(f'switch-{number}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{number} switch comparisons passed')


def check_arguments():
    calls = ['probe', '$f', '$s', 'A::probe', '$a->probe']
    changes = ['', '$x = 9;', 'unset($x);', '$x = [1, 2];']
    for number, (call, change, args) in enumerate(product(calls, changes, ['', '3', '3,4', '3,4,5']), 1):
        body = f'''($x=1, $y=2) {{
            $before = func_get_args(); {change}
            var_dump($before, func_num_args(), func_get_args());
            for ($i=0; $i<func_num_args(); ++$i) var_dump(func_get_arg($i));
        }}'''
        source = f'''<?php
            function probe{body}
            class A {{ static function probe{body} }}
            $a = new A; $f = function {body}; $s = 'probe';
            {call}({args});'''.encode()
        if error := mismatch(f'arguments-{number}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{number} argument inspections passed')


def check_variadics():
    calls = ['probe', '$f', '$s', 'A::probe', '$a->probe', '$method']
    for number, (call, ref, args) in enumerate(product(calls, ['', '&'], ['', ',$x', ',$x,$y', ',$x,$x']), 1):
        body = f'''($first, int {ref}...$rest) {{
            ++$first;
            if (count($rest)) ++$rest[0];
            $rest[] = 99;
            var_dump($rest, func_get_args(), func_num_args());
        }}'''
        source = f'''<?php
            function probe{body}
            class A {{ static function probe{body} }}
            $a = new A; $f = function {body}; $s = 'probe'; $method = A::probe(...);
            $x='3'; $y='8'; {call}(1{args}); var_dump($x, $y);'''.encode()
        if error := mismatch(f'variadic-{number}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{number} variadic comparisons passed')


def check_named():
    cases = product(['probe', '$f', '$o->probe', 'A::probe'],
                    ['c:3,a:1', 'extra:9', '1,c:3,x:4,y:5', 'b:2,x:9,a:1', '1,2,3,4,z:5'],
                    [False, True])
    for number, (call, args, unpack) in enumerate(cases, 1):
        if unpack:
            args = '...[' + ','.join("'%s'=>%s" % tuple(arg.split(':')) if ':' in arg else arg
                                      for arg in args.split(',')) + ']'
        body = '''($a=10,$b=20,$c=30,...$rest){
            var_dump(func_num_args(),func_get_args(),$a,$b,$c,$rest);
        }'''
        source = f'''<?php function probe{body} class A {{static function probe{body}}}
            $o=new A; $f=function{body}; {call}({args});'''.encode()
        compare_source(f'named arguments {number}', source)


def survey(directory, pattern='*.phpt'):
    counts = Counter()
    for path in sorted(directory.rglob(pattern)):
        parts = read_fixture(path)
        result = check_output(*parts) if parts else 'excluded'
        verdict = {'pass': 'PASS', 'excluded': 'EXCLUDED', 'disputed': 'DISPUTED',
                   'unstable': 'DISPUTED'}.get(result, 'FAIL')
        counts[verdict] += 1
        print(verdict, path.relative_to(directory), parts[0].decode() if parts else 'sections', result)
    passed, failed, excluded, disputed = (counts[key] for key in ('PASS', 'FAIL', 'EXCLUDED', 'DISPUTED'))
    print(f'{directory.name}: {passed} passed, {failed} failed, {excluded} excluded, {disputed} disputed')
    return 1 if failed or excluded or disputed or not passed else 0


if __name__ == '__main__':
    root = Path('.tools/php-8.5.7/Zend/tests')
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--survey-map', dest='survey', action='store_const', const='array_map')
    group.add_argument('--survey-generators', dest='survey', action='store_const', const='generators')
    group.add_argument('--survey-unpack', dest='survey', action='store_const', const='array_unpack')
    group.add_argument('--survey-pipe', dest='survey', action='store_const', const='pipe_operator')
    group.add_argument('--survey-foreach', dest='survey', action='store_const', const='foreach')
    group.add_argument('--survey-concat', dest='survey', action='store_const', const='concat')
    group.add_argument('--survey-heredoc', dest='survey', action='store_const', const='heredoc_nowdoc')
    group.add_argument('--survey-numbers', dest='survey', action='store_const', const='numeric_literal_separator')
    group.add_argument('--survey-statics', dest='survey', action='store_const', const='static_variables')
    group.add_argument('--survey-steps', dest='survey', action='store_const', const='in-de-crement')
    group.add_argument('--survey-args', dest='survey', action='store_const', const='arg_unpack')
    group.add_argument('--survey-named', dest='survey', action='store_const', const='named_params')
    group.add_argument('--survey-anon', dest='survey', action='store_const', const='anon')
    group.add_argument('--survey-types', dest='survey', action='store_const', const='type_declarations')
    group.add_argument('--survey-intersections', dest='survey', action='store_const', const='type_declarations/intersection_types')
    group.add_argument('--survey-dnf', dest='survey', action='store_const', const='type_declarations/dnf_types')
    group.add_argument('--survey-nullable', dest='survey', action='store_const', const='nullable_types')
    group.add_argument('--survey-constants', dest='survey', action='store_const', const='constants')
    group.add_argument('--survey-enums', dest='survey', action='store_const', const='enum')
    group.add_argument('--survey-readonly', dest='survey', action='store_const', const='readonly_props')
    group.add_argument('--survey-readonly-classes', dest='survey', action='store_const', const='readonly_classes')
    group.add_argument('--survey-setters', dest='survey', action='store_const', const='asymmetric_visibility')
    group.add_argument('--survey-hooks', dest='survey', action='store_const', const='property_hooks')
    group.add_argument('--survey-indirect', dest='survey', action='store_const', const='indirect_function_call')
    group.add_argument('--survey-variadic', dest='survey', action='store_const', const='variadic')
    group.add_argument('--survey-unions', dest='survey', action='store_const', const='type_declarations/union_types')
    group.add_argument('--survey-callbacks', dest='survey', action='store_const', const='call_user_functions')
    group.add_argument('--survey-coercion', dest='survey', action='store_const', const='type_coercion')
    group.add_argument('--survey-inheritance', dest='survey', action='store_const', const='inheritance')
    group.add_argument('--survey-traits', dest='survey', action='store_const', const='traits')
    group.add_argument('--survey-magic', dest='survey', action='store_const', const='magic_methods')
    group.add_argument('--survey-exceptions', dest='survey', action='store_const', const='exceptions')
    group.add_argument('--survey-try', dest='survey', action='store_const', const='try')
    group.add_argument('--survey-closures', dest='survey', action='store_const', const='closures')
    group.add_argument('--survey-arrows', dest='survey', action='store_const', const='arrow_functions')
    group.add_argument('--survey-callables', dest='survey', action='store_const', const='first_class_callable')
    group.add_argument('--survey-match', dest='survey', action='store_const', const='match')
    group.add_argument('--survey-coalesce', dest='survey', action='store_const', const='coalesce')
    group.add_argument('--survey-nullsafe', dest='survey', action='store_const', const='nullsafe_operator')
    group.add_argument('--survey-list', dest='survey', action='store_const', const='list')
    group.add_argument('--survey-switch', dest='survey', action='store_const', const='switch')
    group.add_argument('--survey-offsets', dest='survey', action='store_const', const='offsets')
    group.add_argument('--survey-class-name', dest='survey', action='store_const', const='class_name')
    if directory := parser.parse_args().survey:
        if directory == 'array_map':
            raise SystemExit(survey(root.parents[1] / 'ext/standard/tests/array', 'array_map*.phpt'))
        raise SystemExit(survey(root / directory))
    compare_source('prepend through an alias moves both active reference loops', b'''<?php
        function prepend(&$a){array_unshift($a,8,9);}
        $a=[1,2,3];$once=true;
        foreach($a as &$v){echo $v;foreach($a as &$w){echo $w;if($once){prepend($a);$once=false;}}}
        var_dump($a);''')
    compare_source('cast keys keep visibility bytes outside foreach', br'''<?php
        $o=(object)["\0A\0b"=>42,"\0*\0c"=>24];var_dump($o,(array)$o,get_object_vars($o));''')
    compare_source('short tags and newline swallowing', b'A<? echo 1;?>\r\n\r\n<?= __LINE__ ?>', b'A1\r\n3')
    compare_source('literal and dynamic defined disagree on a file-local halt offset', b'''<?php
        $name='__COMPILER_HALT_OFFSET__';
        var_dump(defined('__COMPILER_HALT_OFFSET__'),defined($name),constant($name));
        __halt_compiler();\xff''')
    for end in [b';', b'?>\r\n']:
        prefix = b'#!php\n<?php /* \xc3\xa9 */ echo __COMPILER_HALT_OFFSET__; __HaLt_CoMpIlEr ( )'+end
        compare_source('halt counts source bytes '+repr(end), prefix+b'\xf0\x9f\x80', str(len(prefix)).encode())
    for fake in [b'// __halt_compiler();', b'echo "__halt_compiler();";']:
        status, output, _ = run(['./php_blood', '--php'], b'<?php echo 1;'+fake+b'\xff')
        if status != 2 or output:
            raise SystemExit('Invalid source ran after a false halt directive')
    compare_source('products bind before sums and omitted arguments stop at the first failure', b'''<?php
        class A{const N=7; public $x=1+self::N*3-14/2%4;public $y="v" . 6/3*4+1;}
        var_dump(new A);
        function f($n=6/0 + MISSING){return $n;}
        var_dump(f(9));try{f();}catch(Throwable $e){echo $e->getMessage();}''')
    compare_source('location constants in defaults keep their declaration line', b'''<?php
        namespace Example;
        function where($source=[__DiR__, __FiLe__, __LiNe__, __NameSpace__]) {var_dump($source);}
        where();''')
    compare_source('line comments stop at close tags', b'<?PHP // ?>yes<?php # ?>!<?= "?>" ?>', b'yes!?>')
    compare_source('nested template blocks', b'''<?php foreach([0,1,2] as $i): ?><?php if(!$i): ?>a<?php elseif($i==1): ?>b<?php else: ?><?= $i ?><?php endif; endforeach; ?>''', b'ab2')
    compare_source('loop control across tags', b'<?php for($i=0;$i<3;$i++): if($i==1) continue; ?>[<?=$i?>]<?php endfor; while($i>1): echo --$i; endwhile;', b'[0][2]21')
    compare_source('a later namespace block shadows a builtin only in direct calls', br'''<?php
        namespace A { $f='strlen'; var_dump(strlen('abc'), $f('abc'), \strlen('abc')); }
        namespace B { var_dump(strlen('abc')); }
        namespace A { function strlen($s) {return 99;} }''', b'int(99)\nint(3)\nint(3)\nint(3)\n')
    compare_source('group imports in types and dynamic construction', br'''<?php
        namespace B; class X{} function test(){return 2;} const C=3;
        namespace A; use B\{X as Y, function test as t, const C};
        function f(Y $x): Y {return $x;} $n=Y::class; var_dump(f(new $n) instanceof Y,t(),C);''')
    compare_source('constant fallback changes after runtime definition', br'''<?php
        namespace { const C=1; } namespace A { var_dump(C); const C=2; var_dump(C,\C); }''')
    for case in ZEND_CASES:
        name = case + '.phpt'
        parts = fixture_parts(root / name)
        if parts is None:
            raise SystemExit(f'{name}: unexpected PHPT sections')
        compare_source(name, *parts)
    total = sum(1 for _ in root.rglob('*.phpt'))
    print(f'{len(set(ZEND_CASES))} selected Zend tests passed out of {total} files in Zend/tests')
    output = root.parents[1] / 'tests/output'
    for case in ['ob_get_clean_basic_001', 'ob_get_clean_basic_002', 'ob_get_contents_basic_001',
                 'ob_get_length_basic_001', 'ob_start_basic_001', 'ob_get_status', 'bug60321', 'gh16135']:
        compare_source('output '+case, *fixture_parts(output / (case+'.phpt')))
    reflection = root.parents[1] / 'ext/reflection/tests'
    for case in ['closures_002', 'closures_003', 'closures_004', 'parameters_001']:
        compare_source('reflection '+case, *fixture_parts(reflection / (case+'.phpt')))
    for case in ['getPosition_basic', 'isVariadic_basic', 'invalidMethodInConstructor',
                 'DefaultValueConstant_basic1', 'DefaultValueConstant_basic2', 'DefaultValueConstant_error']:
        compare_source('ReflectionParameter '+case, *fixture_parts(reflection / ('ReflectionParameter_'+case+'.phpt')))
    for case in ['001', 'getExtensionName', 'isDeprecated_basic',
                 'construct.001', 'getClosureThis', 'getClosureUsedVariables', 'getClosure_basic',
                 'getNamespaceName', 'isAnonymous', 'isClosure_basic', 'isGenerator_basic', 'isVariadic_basic']:
        compare_source('ReflectionFunction '+case, *fixture_parts(reflection / ('ReflectionFunction_'+case+'.phpt')))
    compare_source('reflection traits003', *fixture_parts(reflection / 'traits003.phpt'))
    compare_source('reflection enum case', *fixture_parts(reflection / 'ReflectionClassConstant_isEnumCase.phpt'))
    for case in ['static_properties_002', 'static_properties_with_typed_class_constants1',
                 'bug32981', 'bug63614', 'ReflectionMethod_getStaticVariables_basic_extra_bleed']:
        compare_source('reflection '+case, *fixture_parts(reflection / (case+'.phpt')))
    for case in ['constructor_basic', 'constructor_error2', 'getPrototype_basic', 'hasPrototype_basic',
                 'returnsReference_basic', 'getClosure_basic', 'getClosure_error', 'invoke_error1',
                 'invoke_on_abstract_method_after_setAccessible', 'invokeArgs_error2']:
        compare_source('ReflectionMethod '+case, *fixture_parts(reflection / ('ReflectionMethod_'+case+'.phpt')))
    for case in ['getModifiers.001', 'hasDefaultValue', 'isDefault_basic', 'isDynamic_basic', 'isFinal', 'isInitialized',
                 'setValue_readonly', 'typed_static', 'getModifiers_basic', 'getSettableType']:
        compare_source('ReflectionProperty '+case, *fixture_parts(reflection / ('ReflectionProperty_'+case+'.phpt')))
    for case in ['getName_basic', 'getNamespaceName', 'getModifiers_basic', 'isEnum', 'isAbstract_basic',
                 'hasMethod_002', 'hasMethod_basic', 'hasProperty_001', 'hasProperty_002', 'hasProperty_basic',
                 'getStaticPropertyValue_001', 'setStaticPropertyValue_001', 'setStaticPropertyValue_003',
                 'hasConstant_001', 'hasConstant_002', 'hasConstant_basic', 'getConstants_basic',
                 'getConstant_typed', 'getReflectionConstant',
                 'getInterfaceNames_basic', 'getInterfaces_001', 'getInterfaces_002', 'isSubclassOf_basic',
                 'isInternal_basic', 'isUserDefined_basic', 'isFinal_basic', 'isInterface_basic', 'isAnonymous',
                 'isInstantiable_basic', 'isInstantiable_variation', 'isInstance_basic', 'isCloneable_002']:
        compare_source('ReflectionClass '+case, *fixture_parts(reflection / ('ReflectionClass_'+case+'.phpt')))
    spl = root.parents[1] / 'ext/spl/tests'
    for case in ['ArrayObject/array_014', 'iterator_count_array', 'iterator_to_array_array',
                 'class_uses_basic', 'class_uses_basic2', 'class_implements_basic', 'class_implements_basic2',
                 'ArrayObject/array_004', 'ArrayObject/array_008', 'ArrayObject/ArrayObject_illegal_offset',
                 'ArrayObject/arrayObject_clone_basic1', 'ArrayObject/arrayObject_offsetExists_nullcheck',
                 'SplObjectStorage/observer_001', 'SplObjectStorage/bug53144', 'SplObjectStorage/bug61453',
                 'SplObjectStorage/SplObjectStorage_current_empty_storage',
                 'SplObjectStorage/SplObjectStorage_getInfo_empty_storage',
                 'SplObjectStorage/SplObjectStorage_setInfo_empty_storage',
                 'SplObjectStorage/SplObjectStorage_removeAllExcept_basic',
                 'SplObjectStorage/SplObjectStorage_seek']:
        compare_source('SPL '+case, *fixture_parts(spl / (case+'.phpt')))
    standard = root.parents[1] / 'ext/standard/tests'
    cases = '''
        url/base64_encode_basic_002
        strings/htmlspecialchars strings/htmlspecialchars_basic
        strings/htmlspecialchars_decode_variation3 strings/htmlspecialchars_decode_variation7
        strings/html_entity_decode1 strings/html_entity_decode_html4
        strings/pack_arrays general_functions/var_export_basic1
        strings/pack_float strings/hex2bin_basic
        strings/get_html_translation_table_basic1 strings/get_html_translation_table_basic3
        strings/get_html_translation_table_basic7 strings/get_html_translation_table_basic8
        math/intdiv math/floorceil math/log math/fdiv math/fpow
        general_functions/is_callable_abstract_method general_functions/is_callable_anon
        general_functions/settype_typed_property general_functions/gettype_settype_error
        general_functions/var_export_basic2 general_functions/var_export_basic4 general_functions/var_export_basic7
        general_functions/var_export_bug66179 general_functions/var_export_bug71314
        serialize/counting_of_references serialize/__serialize_002 serialize/sleep_deref
        serialize/__serialize_001 serialize/__serialize_004 serialize/__serialize_005
        serialize/unserialize_allowed_classes_option_invalid_value
        serialize/overwrite_untyped_ref serialize/typed_property_ref_overwrite serialize/typed_property_refs
        serialize/serialization_objects_incomplete serialize/unserialize_allowed_classes_option_invalid_class_names
        general_functions/print_r_array_circular general_functions/print_r_object_circular
        general_functions/print_r_bools general_functions/print_r_null
        strings/str_ireplace strings/str_replace_array_refs2
        versioning/version_compare versioning/version_compare_invalid_operator versioning/version_compare_op_abbrev
        strings/printf_basic1 strings/printf_basic2 strings/printf_basic4 strings/printf_basic5
        strings/printf_basic3 strings/printf_basic6 strings/printf_basic9 strings/printf_error strings/sprintf_star
        strings/vprintf_basic1 strings/vprintf_basic2 strings/vprintf_basic4 strings/vprintf_basic5
        strings/vprintf_basic3 strings/vprintf_basic6 strings/vprintf_basic8 strings/vprintf_basic9
        strings/vprintf_variation5 strings/vprintf_variation6 strings/vprintf_variation17
        strings/vprintf_variation18 strings/vprintf_variation19_64bit
        strings/vprintf_basic7_64bit strings/vprintf_variation4_64bit strings/vprintf_variation11_64bit
        strings/vprintf_variation12_64bit strings/vprintf_variation13_64bit strings/vprintf_variation14_64bit
        strings/vprintf_variation16_64bit
        strings/strval_error strings/strval_variation2
        array/array_combine
        array/array_replace array/array_merge_replace_recursive_refs array/array_replace_merge_recursive_ref
        array/bug20381 array/bug48854 array/bug72622 array/bug42177 array/bug70808 array/bug76505 array/bug65251
        array/array_fill array/array_fill_error array/array_fill_variation6
        array/array_pad array/array_pad_too_large_padding
        array/array_unshift array/array_splice_basic array/array_splice_variation1 array/array_splice_variation3
        array/array_change_key_case array/array_change_key_case_variation
        array/array_diff_assoc array/array_diff_key2 array/array_diff_key_basic
        array/array_diff_key_variation4 array/array_diff_key_variation6 array/array_diff_key_variation8
        array/array_intersect_key_basic array/array_intersect_key_variation4
        array/array_intersect_key_variation6 array/array_intersect_key_variation8
        strings/str_contains strings/str_ends_with strings/str_starts_with strings/stripos
        strings/strnatcmp_basic strings/strncasecmp_error strings/strncasecmp_variation1
        strings/strncasecmp_variation3 strings/strncasecmp_variation6 strings/strncasecmp_variation7
        strings/strncasecmp_variation9 strings/strncmp_error strings/strncmp_variation7 strings/strncmp_variation9
        strings/strpos_number strings/strpos_variation1 strings/strripos strings/strripos_basic1
        strings/strripos_basic2 strings/strripos_offset strings/strripos_variation1 strings/strripos_variation2
        strings/strripos_variation3 strings/strripos_variation4 strings/strripos_variation5 strings/strripos_variation6
        strings/strrpos strings/strrpos_negative_offset strings/strrpos_offset strings/strrpos_variation14
        strings/substr_count_basic strings/stristr2 strings/stristr_basic strings/strrchr strings/strstr2 strings/strstr_variation1
        strings/substr_int_min
        strings/explode_variation4 strings/explode_variation5 strings/explode_variation6
        strings/implode_error strings/join_basic strings/join_error
        strings/chop_variation5 strings/ltrim_basic strings/rtrim_basic strings/trim strings/trim_basic
        strings/str_split_basic strings/str_split_variation6 strings/str_split_variation7
        strings/str_rot13_basic strings/ucwords_basic strings/ucwords_variation2
        strings/ucwords_variation3 strings/ucwords_variation4
        strings/addslashes_basic strings/stripslashes_variation3 strings/stripslashes_variation4
        strings/quotemeta_basic strings/quotemeta_basic_1
        strings/bin2hex strings/bin2hex_basic strings/str_increment_basic strings/str_increment_errors
        strings/str_decrement_basic strings/str_decrement_errors strings/str_decrement_underflow
        array/array_first_last_errors array/current_basic array/current_variation3 array/current_variation4
        array/current_variation5 array/current_variation6 array/end_basic array/end_variation2 array/end_variation3
        array/key_basic array/key_variation2 array/key_variation3 array/key_variation4 array/next_basic
        array/next_variation2 array/prev_basic array/prev_variation2 array/reset_basic array/reset_variation2
        array/reset_variation3 array/array_search1 array/array_search_variation1 array/array_search_variation2
        array/array_search_variation3 array/in_array_variation1 array/in_array_variation2 array/in_array_variation3
        array/in_array_with_ref array/count_invalid array/count_invalid_mode
        array/array_map_001 array/array_map_variation19
        array/array_walk/array_walk array/array_walk/array_walk_recursive
        array/array_walk/array_walk_recursive1 array/array_walk/bug30266
        array/array_walk/bug34982 array/array_walk/bug42850 array/array_walk/bug61967 array/array_walk/bug79839
        array/array_find_basic array/array_find_key_basic array/array_find_types
        array/array_all_basic array/array_any_basic array/array_filter
        array/array_reduce_return_by_ref array/array_reduce_variation1 array/array_reduce_variation3
        array/array_sum_on_reference array/array_sum_empty_array array/array_product_empty_array
        array/array_product_variation2 array/array_product_variation3 array/array_product_variation4
        array/array_chunk2 array/array_chunk_variation5 array/array_slice_variation1
        array/array_keys_basic array/array_keys_variation_003 array/array_keys_variation_004
        array/array_column_numeric_string_key array/array_column_object_cast array/array_column_property_visibility
        array/array_column_variant array/array_column_variant_objects
        array/range/bug21182 array/range/bug24220 array/range/gh13094 array/range/range_bug70239_0
        array/range/range_bug70239_1 array/range/range_bug71132 array/range/range_bug72017
        array/range/range_inputs_string_digits
        array/compact_no_this array/compact_order array/compact_this array/compact_variation1
        array/extract_error array/extract_typed_ref array/extract_variation6
        array/extract_variation10 array/extract_variation11
        class_object/get_object_vars_variation_001 class_object/get_object_vars_variation_002
        class_object/property_exists_error class_object/get_class_vars_variation2
    '''.split()
    sorts = '''
        array_multisort_basic1 array_multisort_basic2 array_multisort_case array_multisort_error
        array_multisort_incase array_multisort_natural array_multisort_natural_case
        array_multisort_natural_incase array_multisort_stability
        array_multisort_variation1 array_multisort_variation2 array_multisort_variation3
        array_multisort_variation4 array_multisort_variation5 array_multisort_variation6
        array_multisort_variation10 array_multisort_variation11
        arsort_basic arsort_object1 arsort_object2 arsort_variation10 arsort_variation4 arsort_variation5
        arsort_variation6 arsort_variation7 arsort_variation8 arsort_variation9 arsort_variation_escape_sequences
        asort_basic asort_stability asort_variation10 asort_variation4 asort_variation6 asort_variation7
        asort_variation8 asort_variation9 asort_variation_escape_sequences
        krsort_basic krsort_variation10 krsort_variation11 krsort_variation3 krsort_variation4
        krsort_variation5 krsort_variation6 krsort_variation7 krsort_variation9 krsort_variation_escape_sequences
        ksort_basic ksort_variation10 ksort_variation11 ksort_variation3 ksort_variation4
        ksort_variation5 ksort_variation6 ksort_variation7 ksort_variation9 ksort_variation_escape_sequences
        natsort_basic rsort_variation5 rsort_variation_escape_sequences sort_basic sort_variation10
        sort_variation4 sort_variation5 sort_variation6 sort_variation7 sort_variation8 sort_variation9
        sort_variation_escape_sequences
    '''.split()
    cases.extend('array/sort/'+name for name in sorts)
    for case in cases:
        path = standard / (case + '.phpt')
        parts = fixture_parts(path)
        if parts is None:
            raise SystemExit(f'{path}: unexpected PHPT sections')
        compare_source(path.name, *parts)
    print(f'{len(cases)} selected standard extension tests passed')
    compare_source('descending ties keep aliases and historical append keys', b'''<?php
        $x='A2';$a=[10=>'a2',1=>&$x,8=>'a10',90=>4];unset($a[90]);end($a);$copy=$a;
        arsort(flags:SORT_NATURAL|SORT_FLAG_CASE,array:$a);$x='z';$a[]=5;var_dump(key($a),$a,$copy);
        $f=sort(...);var_dump($f($a,SORT_STRING),$a);''')
    compare_source('regular comparisons can form a cycle', b'''<?php
        $a=['11',2,'2a','10','02',5];$b=$a;sort($a);rsort($b);var_dump($a,$b);
        $a=[9=>1];next($a);asort($a);var_dump(key($a));sort($a);var_dump(key($a));''')
    words = [b'', b' ', b'0', b'02', b'2', b' 02', b'a02', b'a2', b'a12', b'a a', b'aa',
             b'2 a', b'2a', b'[', b'A', b'\0', b'\xff']
    values = ','.join(f"hex2bin('{word.hex()}')" for word in words)
    for word in words:
        compare_source(f'byte and natural comparisons for {word!r}', rf'''<?php
            $a=hex2bin('{word.hex()}');foreach([{values}] as $b)echo strnatcmp($a,$b),',',strnatcasecmp($a,$b),',',
                strcmp($a,$b),',',strcasecmp($a,$b),',',strncmp($a,$b,2),',',strncasecmp($a,$b,2),"\n";'''.encode())
    compare_source('unsigned digits and comparator callbacks', b'''<?php
        $hex=dechex(...);foreach([PHP_INT_MIN,-1,0,1,7,64,PHP_INT_MAX] as $n)
            var_dump(decbin($n),decoct(num:$n),$hex($n));
        var_dump(array_map('strnatcmp',['02','a02'],['2','a2']));''')
    compare_source('empty insertion still renumbers and rewinds on unshift', b'''<?php
        $a=[4=>3,8=>5];end($a);var_dump(array_push($a),key($a),$a);
        var_dump(array_unshift($a,...[]),key($a),$a);''')
    compare_source('a failed push leaves earlier appends in place', b'''<?php
        $a=[PHP_INT_MAX-1=>1];$copy=$a;
        try{array_push($a,2,3);}catch(Error $e){echo $e->getMessage();}var_dump($a,$copy);''')
    compare_source('splice separates the input but keeps replacement and removal references', b'''<?php
        $x=1;$a=['a'=>&$x,8=>2,11=>3];unset($a[8]);$copy=$a;
        $s=array_splice(...);$taken=$s($a,0,1,['ignore'=>&$x]);$x=7;var_dump($a,$copy,$taken);
        var_dump(array_splice(replacement:$a,array:$a,offset:PHP_INT_MAX),$a);''')
    compare_source('array insertion captures arguments and writes indirect targets', b'''<?php
        class C {public static array $a=[];} $a=[[]];$name='a';
        array_push($GLOBALS['a'][0],...[1,2]);array_unshift($$name,$a);
        array_push(C::$a,$a);$f=array_push(...);$f($a,3,4);var_dump(C::$a,$a);''')
    compare_source('combine pairs live entries and preserves reference values', b'''<?php
        $x=3;$k=['a','b',1,'1','01'];$v=[1,2,3,4,&$x];unset($k[1],$v[2]);
        $r=array_combine(values:$v,keys:$k);$x=5;var_dump($r,$v);''')
    compare_source('key conversion sees later references', b'''<?php
        class K {function __toString(){global $k;$k='next';return '1';}}
        $k='first';$a=[&$k,new K,&$k];var_dump(array_fill_keys($a,3));
        $k='first';var_dump(array_combine($a,[1,2,3]));''')
    compare_source('key conversion cannot remove values from the pending call', b'''<?php
        class K {function __toString(){global $a,$v;unset($v[0]);$a=[];return 'x';}}
        $a=[new K,2];$v=[1,2];var_dump(array_combine($a,$v),$a,$v);''')
    compare_source('key collisions and binary strings', br'''<?php
        $a=[1,'1','01',-1,'-1','-0',B"a\0b",b'a'];
        var_dump(array_flip($a),array_count_values($a),array_fill_keys([null,false,true,1.5],5));''')
    compare_source('missing columns skip the index, null columns keep it', b'''<?php
        class A{function __isset($k){echo $k;return false;}}
        class B{public $x {get {echo 'g';return null;}}public $id=9;}
        $v=7;$a=[new A,new B,['x'=>&$v],['x'=>2,'id'=>'09'],['x'=>3,'id'=>'9']];
        $b=array_column(column_key:'x',index_key:'id',array:$a);$v=8;var_dump($b);''')
    compare_source('column reads public null but skips uninitialized properties', b'''<?php
        class C{public $x=null;public int $y;function __isset($k){echo 'i',$k;return true;}
            function __get($k){echo 'g',$k;return null;}}
        foreach(['x','y','z'] as $k)var_dump(array_column([new C],$k));''')
    compare_source('array sets compare string spellings and keep duplicate left values', br'''<?php
        $a=[null,false,0,'0',true,1,'1','01',1.5,"a\0b",'a'];
        $b=['','1',1,1.5,"a\0b"]; $c=[false,true,'01','a'];
        var_dump(array_diff($a,$b,$c),array_intersect($a,$b,$c),array_intersect($a,$b),
            array_diff_key($a,$b),array_intersect_key($a,$b,$c),array_diff_assoc($a,$b,$c),
            array_intersect_assoc($a,$b),array_diff(array:$a),array_merge());''')
    compare_source('intersection retains a deleted append index', b'''<?php
        $a=[3=>'x',8=>'y'];unset($a[8]);
        $x=array_intersect($a,[]);$y=array_intersect_key($a,[]);$z=array_diff($a,[]);
        $x[]=1;$y[]=2;$z[]=3;var_dump($x,$y,$z);''')
    compare_source('set copies share references until a key is replaced', b'''<?php
        $x=1;$y=2;$a=['q'=>&$x,8=>&$y];$b=['q'=>3,8=>2];
        $m=array_merge($a,$b);$r=array_replace($a,$b);$i=array_intersect($a,$b);
        $d=array_diff_assoc($a,$b);$i[8]=9;$d['q']=7;$r[8]=8;
        var_dump($a,$m,$r,$i,$d,$x,$y,array_map(array_diff(...),[$a],[$b]));''')
    compare_source('array windows as callables', b'''<?php declare(strict_types=1);
        $f=array_slice(...);var_dump($f,$f([1,2,3],-2),array_map('array_chunk',[[1,2],[3,4]],['1','2']));''')
    compare_source('slice bounds count live elements and clamp before adding', b'''<?php
        $a=[4=>'a',9=>'b','name'=>'c',-2=>'d',7=>'e'];unset($a[9]);
        foreach([PHP_INT_MIN,-5,-2,0,1,4,PHP_INT_MAX] as $offset)
            foreach([PHP_INT_MIN,-3,-1,0,2,null,PHP_INT_MAX] as $length)
                foreach([false,true] as $keep)var_dump(array_slice($a,$offset,$length,$keep));''')
    compare_source('chunk drops string keys by default, slice and reverse keep them', b'''<?php
        $v=1;$a=[4=>'a',9=>'b','name'=>&$v,-2=>'d',7=>'e'];unset($a[9]);
        $b=array_chunk($a,2);$c=array_slice($a,1,preserve_keys:true);$d=array_reverse($a,true);
        $b[0][1]=22;var_dump($a,$b,$c,$d,$v,array_reverse($a),array_chunk($a,3,true),
            array_slice($a,0),array_chunk($a,PHP_INT_MAX),array_chunk([],1));''')
    compare_source('omitted key filter differs from explicit null', b'''<?php
        $a=[null,0,false,'0','',[],1];var_dump(array_keys($a),array_keys($a,null),
            array_keys(array:$a,filter_value:null,strict:true));''')
    compare_source('count shared subarrays once per path', b'''<?php
        $a=[1,2,3];unset($a[1]);$b=[&$a,&$a,[]];$f=sizeof(...);
        var_dump(count($b),sizeof(mode:COUNT_RECURSIVE,value:$b),$f($b,'1'));
        var_dump(count($b,$b=1));''', b'int(3)\nint(7)\nint(7)\nint(7)\n')
    compare_source('recursive count only descends into arrays', b'''<?php
        class C implements Countable{function count():int{echo 'C';return -2;}}
        $a=new C;$f=count(...);var_dump(sizeof(value:$a,mode:1),$f($a,1),count([[$a]],1));''',
        b'CCint(-2)\nint(-2)\nint(2)\n')
    values = "null,true,false,0,1,42,1.5,'','0','1','01','42','4.2e1','hello',[],[1],['1'],NAN,INF,-INF"
    for needle in values.split(','):
        compare_source(f'search keys and membership for {needle}', f'''<?php
            $x={needle};foreach ([{values}] as $y) foreach ([true,false] as $strict) {{
                var_dump(array_search($x,['a'=>$y],$strict),in_array($x,[$y],$strict));
            }}'''.encode())
    compare_source('a named argument changes when the first variable is read', b'''<?php
        $x=1;var_dump(in_array($x,[$x=2],true));
        $x=1;var_dump(in_array($x,[$x=2],strict:true));
        $x=1;var_dump(array_key_exists($x,[2=>($x=2)]));
        $x=1;var_dump(key_exists($x,[2=>($x=2)]));''', b'bool(true)\nbool(false)\nbool(true)\nbool(false)\n')
    compare_source('key coercion, null entries and deletion', b'''<?php
        $a=[0=>null,1=>false,'01'=>3,''=>null];
        foreach([false,true,1.5,null,'0','01','+1'] as $key){var_dump(array_key_exists($key,$a),isset($a[$key]));}
        unset($a['01'],$a['']);var_dump(array_is_list($a));unset($a[0]);var_dump(array_is_list($a));
        var_dump(array_is_list([]),array_is_list([1=>1,0=>2]));''')
    compare_source('direct and callable invalid offsets report different type errors', b'''<?php
        $f=array_key_exists(...);try{array_key_exists([],[]);}catch(TypeError $e){echo $e->getMessage();}
        try{$f([],[]);}catch(TypeError $e){echo $e->getMessage();}
        try{array_key_exists(array:[],key:[]);}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('lookup argument errors stop later evaluation', b'''<?php
        try{in_array(needle:1,wat:print 3,haystack:print 4);}catch(Error $e){echo $e->getMessage();}
        try{array_search(1,needle:print 3);}catch(Error $e){echo $e->getMessage();}
        try{array_search(strict:true);}catch(ArgumentCountError $e){echo $e->getMessage();}
        try{array_search(1,[],[]);}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('exhausted cursor separates on write', b'''<?php
        $a=[1,2];end($a);next($a);$b=$a;$b[]=3;var_dump(key($a),key($b));
        $a[]=3;var_dump(key($a));''', b'NULL\nint(0)\nint(2)\n')
    compare_source('packed holes survive conversion past the last entry', b'''<?php
        $a=[2=>2];next($a);$a[0]=8;var_dump(key($a));$a[]=9;var_dump(key($a));
        $a[]=10;var_dump(key($a));''', b'NULL\nNULL\nint(4)\n')
    compare_source('endpoint reads leave the cursor on a false value', b'''<?php
        $a=['k'=>[1],4=>false,2=>null];next($a);
        var_dump(array_first($a),array_last($a),array_key_first($a),array_key_last($a),pos($a),key($a));
        unset($a[4]);var_dump(key($a),current($a));''')
    compare_source('array callbacks distinguish references from copied arguments', b'''<?php
        $a=[1,2,3];$f=next(...);var_dump($f,$f($a),key($a));
        var_dump(call_user_func('next',$a),key($a));
        try{$a |> next(...);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('print binds tighter than or, echo takes the entire expression',
                   b'<?php print 0 or print 2;echo 0 or print 2;var_dump(0) or print 1;', b'021int(0)\n1')
    compare_source('only simple variables stay live across the right operand', b'''<?php
        $x=true;$a=[true];var_dump($x xor ($x=false),$a[0] xor ($a[0]=false));
        $x=2;$a=[2];var_dump($x + ($x=0),$a[0] + ($a[0]=0));''',
        b'bool(false)\nbool(true)\nint(0)\nint(2)\n')
    compare_source('assignment precedes keyword logic and skipped branches leave aliases alone', b'''<?php
        $a=[1,2];$r=&$a;$x=false and array_pop($a);$y=true OR array_shift($r);
        $z=false || true;var_dump($x,$y,$z,$a,true xor true and false or false);''')
    compare_source('shift preserves references, separates copies and renumbers only integers', b'''<?php
        $a=[-5=>[1],"x"=>2,8=>3];$r=&$a[8];$b=$a;$v=array_shift($a);$r=5;$a[]=6;
        var_dump($a,$b,$v);''')
    compare_source('pop rewinds the append cursor only at the frontier', b'''<?php
        foreach([[-5=>1],[1=>1,9=>2],[2=>1,9=>2,3=>4],[]] as $a){
            var_dump(array_pop($a));$a[]=5;var_dump($a);
        }
        $a=[];var_dump(array_shift($a));try{array_pop($x);}catch(TypeError $e){echo $e->getMessage();}''')
    check_loop_exits()
    check_switches()
    check_arguments()
    check_variadics()
    check_named()
    compare_source('named parameter order differs from evaluation order', b'''<?php
        function mark($n){echo $n;return $n;}function f($a,$b=2,$c=3){echo ':',$a,$b,$c;}
        f(c:mark(4),a:mark(1));''', b'41:124')
    compare_source('named reference survives a reference return and property fetch', b'''<?php
        function &id(&$n){return $n;}function bump(&$x){$x++;}
        $n=1;$o=(object)['n'=>4];bump(x:id($n));bump(x:$o->n);echo $n,$o->n;''', b'25')
    compare_source('missing, case-sensitive, repeated and misplaced arguments', b'''<?php
        function f($a,$b){} foreach([['b'=>1],['A'=>1],['a'=>2,3]] as $args){
            try{f(...$args);}catch(Error $e){echo $e::class,':',$e->getMessage();}}
        try{f(...['a'=>2],...['a'=>4]);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('unpacked offsets are temporaries unless already aliased', b'''<?php
        function bump(&$x){$x++;} $a=[[1]]; bump(...$a[0]); echo $a[0][0];
        $b=$a[0]; bump(...$b); echo $b[0],$a[0][0]; $n=1; $c=[[&$n]]; bump(...$c[0]); echo $n;''', b'1212')
    compare_source('capture each spread before evaluating the next', b'''<?php
        function change(&$a){$a[0]=9;return [4];} function f($x,$y){echo $x,$y;}
        $a=[1]; f(...$a,...change($a));echo $a[0];''', b'149')
    compare_source('positional keys repeat, canonical integer strings lose their names', b'''<?php
        function g(){yield 8=>1;yield 8=>2;yield '3'=>3;yield '03'=>4;}
        function f(...$args){var_dump($args,func_num_args());}
        f(...g());f(...iterator_to_array(g()));''')
    compare_source('a duplicate key aborts the producer before its next yield', b'''<?php
        function g(){yield 'a'=>1;yield 'a'=>2;echo 'bad';}function f(...$args){echo 'bad';}
        try{f(...g());}catch(Error $e){echo $e->getMessage();}''', b'Named parameter $a overwrites previous argument')
    compare_source('dump validates all arguments before emitting the first', b'''<?php
        function g(){yield 1;yield 'x'=>2;}
        try{var_dump(0,...g());}catch(ArgumentCountError $e){echo $e->getMessage();}
        var_dump(1,...[2],...new ArrayIterator([3]));''')
    compare_source('unpacked arguments survive nested inspection and traces', b'''<?php
        function fail(){throw new Exception;}
        function f($a,$b,...$rest){$a++;$rest[0]++;var_dump(func_get_args(),func_num_args(),func_get_arg(2));fail();}
        try{f(1,...[8=>2,-2=>3],...[],...[4]);}catch(Exception $e){echo $e->getTraceAsString();}''')
    compare_source('invalid spread skips later expressions', b'''<?php
        function later(){echo 'bad';return [];} function f(...$a){echo 'bad';}
        try{f(...true,...later());}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('padding changes numeric keys only when it grows the array', b'''<?php
        $v=1;$a=[8=>&$v,'x'=>2,-7=>3];$pad=array_pad(...);
        foreach([-5,-3,0,3,5] as $n){$b=$pad($a,$n,[4]);$v++;$b[]=9;var_dump($b);}
        var_dump(array_fill(value:10,count:'2',start_index:-3));''')
    compare_source('case conversion keeps first position and last reference', br'''<?php
        $v=3;$a=['A'=>1,4=>2,'a'=>&$v,"Z\0\xff"=>4];
        $b=array_change_key_case(case:-1,array:$a);$v=5;var_dump($b,array_change_key_case($a,CASE_LOWER));''')
    compare_source('last numeric slot can be reused but not overwritten by append', b'''<?php
        $a=[PHP_INT_MAX-1=>1];$a[]=2;try{$a[]=3;}catch(Error $e){echo $e->getMessage();}
        unset($a[PHP_INT_MAX]);$a[]=4;var_dump($a);
        try{var_dump([PHP_INT_MAX-1=>0,...[1,2]]);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('array_fill shares objects and separates arrays', b'''<?php
        $a=array_fill(-2,3,[1]);$a[-1][0]=9;$a[]=2;var_dump($a,array_fill(7,0,null));
        $b=array_fill(3,2,new stdClass);$b[3]->x=9;var_dump($b);
        foreach([-1,2147483648,2] as $n){try{array_fill(PHP_INT_MAX,$n,0);}catch(Throwable $e){echo $e->getMessage();}}''')
    compare_source('foreach writes the value before evaluating the key destination', b'''<?php
        class A {function __set($k,$v){echo $k,$v;}}
        $a=new A; foreach([3=>4] as $a->k=>$a->v){}
        $i=0;$b=[];foreach([5=>7,3=>9] as $b[$i++]=>$b[$i++]){}var_dump($b);''')
    compare_source('foreach property keeps a reference to the last item', b'''<?php
        $a=[1,2];$o=new stdClass;foreach($a as &$o->x){++$o->x;}
        $o->x=9;var_dump($a);''')
    compare_source('defined variables separate plain values but keep reference groups', b'''<?php
        function f($x){$y=&$x;$z=4;$name='dynamic';$$name=2;$t=get_defined_vars();
            $t['y']++;$t['z']++;var_dump($x,$z,$t);}f(1);''')
    compare_source('foreach unsets a global without unsetting its alias or local', b'''<?php
        function remove(){ $x=3; foreach(['x','missing'] as $key) unset($GLOBALS[$key]); echo $x; }
        $x=7; $alias=&$x; remove(); var_dump(isset($x),$alias);''', b'3bool(false)\nint(7)\n')
    compare_source('constructor and instance method receive caller cells', b'''<?php
        class A {
            function __construct(&$n) { $n = 3; }
            function bump(&$x, &...$ys) { ++$x; foreach ($ys as &$y) ++$y; }
        }
        $o = new A($a); $b = [2, 7]; $o->bump($a, $b[0], $b[1]); var_dump($a, $b);''')

    compare_source('conditional calls resolve before evaluating arguments', b'''<?php
        $n = 0;
        try { Late(++$n); } catch (Error $e) { echo $e->getMessage(); }
        var_dump($n, function_exists('late'), is_callable('late'));
        if (false) { function late($x) { return 0; } }
        else { function late($x) { return $x+1; } }
        var_dump(LATE(++$n), function_exists('Late'), is_callable('late'));''')
    compare_source('nested declaration escapes its frame and preserves references', b'''<?php
        function install() { function bump(&$n) { return ++$n; } }
        var_dump(function_exists('install'), function_exists('bump'));
        install(); $f = bump(...); $x = 3;
        var_dump($f($x), bump($x), $x);''')
    compare_source('argument snapshots dereference the live parameter', b'''<?php
        function modify(&$n) { $before = func_get_args(); $n = 7; var_dump($before, func_get_args()); }
        $x = 1; modify($x); var_dump($x);''')
    compare_source('missing arguments throw at the call site', b'''<?php
        function needs($x, $y, $z=3) { echo 'never'; }
        try { needs(1); } catch (ArgumentCountError $e) { echo $e->getMessage(); }
        try { call_user_func('needs'); } catch (TypeError $e) { echo $e->getMessage(); }''')

    compare_source('only a direct numeric literal bypasses strict defined checks', b'''<?php
        declare(strict_types=1); define("1",42); $n=1;
        var_dump(defined(1));
        try {defined($n);} catch(TypeError $e) {echo $e->getMessage();}''')
    compare_source('named constant calls convert Stringable names once', b'''<?php
        class N {function __toString(){echo "s"; return "N";}}
        $n=new N; define(value:22,constant_name:$n);
        var_dump(constant(name:$n),defined(constant_name:$n));''')
    compare_source('constant calls through first-class and array callbacks', b'''<?php
        call_user_func_array("define",["X",2]); $f=constant(...); $g=defined(...);
        var_dump($f("X"),$g("X"),array_map("constant",["X"]));''')
    compare_source('a constant drops references but retains object identity', b'''<?php
        $n = 1; $o = new stdClass; $o->n =& $n;
        define('PAIR', [&$n, $o]); $n = 9;
        var_dump(PAIR[0], PAIR[1]->n, PAIR[1] === $o);''', b'int(1)\nint(9)\nbool(true)\n')
    compare_source('define forgets deleted high keys but assignment remembers', b'''<?php
        $a = [1, 12 => 2]; unset($a[12]); define('SAVED', $a);
        $b = SAVED; $a[] = 3; $b[] = 4; var_dump($a, $b, SAVED);''')
    compare_source('shared siblings are valid, recursive arrays are not', b'''<?php
        $x = 1; $a = [&$x]; define('GOOD', [$a, $a]); $x = 7;
        $a[] =& $a;
        try { define('BAD', $a); } catch (ValueError $e) { echo $e->getMessage(); }
        var_dump(GOOD, defined('BAD'));''')
    compare_source('defaults separate instances, arguments and persistent statics', b'''<?php
        class A { const V = ['n'=>[1,2]]; public array $x = self::V; }
        function bump(&$v) { ++$v; }
        function f(array $x = [[1]]) { static $s = [0]; ++$s[0]; ++$x[0][0]; return [$x, $s]; }
        $a = new A; $b = new A; bump($a->x['n'][0]);
        var_dump($a->x, $b->x, A::V['n'][0], f(), f(), f()[1][0]);''')
    compare_source('closure clones separate array statics', b'''<?php
        $f = function () { static $a = [1]; $a[] = 2; return $a; };
        var_dump($f); $f(); $g = clone $f; var_dump($f(), $g());''')
    compare_source('nullsafe return skips computed offset', b'''<?php
        $o = null; $i = 0; var_dump($o?->get()[++$i], $i);''', b'NULL\nint(0)\n')
    compare_source('recursive constant reports the referring expression', b'''<?php
        class Cycle { const A = self::B; const B = self::A; }
        try { echo Cycle::A; } catch (Error $e) { echo $e->getMessage(); }''')
    compare_source('computed key evaluated once and live key read on insertion', b'''<?php
        $i = 0; $a = []; $a[++$i] ??= 42; var_dump($a, $i);
        $x = 1; var_dump([$x => ++$x]);
        $x = 1; var_dump([$x + 0 => ++$x]);
        $b = [1]; var_dump([$b[0] => ++$b[0]]);''')
    compare_source('loose switch versus strict match', b'''<?php
        switch ('1'): case '01': echo 'a'; break; case '1': echo 'b'; endswitch;
        echo match ('1') { '01' => 'a', '1' => 'b' };''', b'ab')
    compare_source('live match slot versus computed values', b'''<?php
        $x = 0; echo match ($x) { ++$x => 'first', 0 => 'zero', 1 => 'one' };
        $x = 0; echo match ($x + 0) { ++$x => 'first', 0 => 'zero', 1 => 'one' };
        $a = [0]; echo match ($a[0]) { ++$a[0] => 'first', 0 => 'zero', 1 => 'one' };''', b'firstzerozero')
    compare_source('match skips default, grouped alternatives and throwing arms', b'''<?php
        $x = 1; echo match ($x) { default => throw new Error(), '1' => 0, 1, ++$x => 42 };
        var_dump($x, false ? ++$x : 7, $x ?: ++$x, $x);''')
    compare_source('a globals snapshot keeps existing aliases but separates ordinary values', b'''<?php
        $a=1;$r=&$a;$b=3;$g=$GLOBALS;$a++;$b++;var_dump($g['a'],$g['b']);$g['r']=9;var_dump($a);
        function view(){ $a=22;$copy=$GLOBALS;var_dump($copy['a']); } view();''')
    compare_source('global references cross frames without replacing same-named locals', b'''<?php
        function f(){ $x=10;$y=4;$GLOBALS['x']=&$y;$y++;$GLOBALS['a'][]=3;
            $r=&$GLOBALS['a'][1];$r++;unset($GLOBALS['missing']->x);var_dump($x);}
        $a=[1];$b=$a;f();var_dump($x,$a,$b);''')
    compare_source('reference parameters reach computed variables and static offsets', b'''<?php
        class C{static $a=[4];}function plus(&$r){$r++;}
        $x=2;$name='x';plus($$name);plus(r:$GLOBALS['x']);plus(C::$a[0]);var_dump($x,C::$a);
        try{plus(1);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('quiet missing paths, false and zero', b'''<?php
        $a = [0, false, null]; $i = 0;
        $a[0] ??= ++$i; $a[1] ??= ++$i; $a[2] ??= ++$i;
        $GLOBALS['x'] ??= ++$i; $GLOBALS['x'] ??= ++$i;
        var_dump($a, $missing[1] ?? $a[3] ?? 7, $x, $i);''')
    compare_source('nested destructuring separates the original copy', b'''<?php
        $a = [[1,2],3]; $b = $a; [[$x,&$y],$z] = $a;
        $y = 9; var_dump($a, $b, $x, $z);''')
    compare_source('invalid destructuring references are catchable', b'''<?php
        foreach ([1, true, 'abc', new stdClass] as $v) {
            try { [&$x] = $v; } catch (Error $e) { echo $e->getMessage(); }
        }''')
    compare_source('descending and single ranges, binary repetition', b'''<?php
        var_dump(range(2,-2), range(3,3), str_repeat(hex2bin('ff00'), 2), str_repeat('x', 0));
        try { str_repeat('x', -1); } catch (ValueError $e) { echo $e->getMessage(); }''')

    for mode, refs in product(range(7), [0, 256]):
        compare_source(f'extract mode {mode}, refs {refs}', f'''<?php
            $x=null; $a=['x'=>1,'y'=>2,0=>3,'4j'=>4,'bad name'=>5,''=>6]; $copy=$a;
            var_dump(extract($a,{mode+refs},'p')); $a['x']=9; $a['y']=8;
            var_dump($x,$y??null,$p_x??null,$p_y??null,$p_0??null,$p_4j??null,$p_??null,$copy);
        '''.encode())
    compare_source('extract can replace its own input', b'''<?php
        $a=['a'=>1,'x'=>2]; var_dump(extract($a,EXTR_REFS),$a,$x);''')
    compare_source('compact keeps numeric strings and drops outer aliases', b'''<?php
        ${'1'}='hello'; $a=1; $b=&$a; $names=['b','1'];
        $x=compact([$names,$names]); $a=2;
        var_dump($x,array_keys($x),isset($x[1]));''')
    compare_source('read the target name after assigning the RHS', b'''<?php
        $n='x'; $$n=($n='y'); var_dump(isset($x),$y);
        $n='a'; $a='b'; $b=5; var_dump($$$n);
        ${false}=1; ${true}=2; var_dump(${null},${'1'});''')
    compare_source('import an uncached global then detach its name', b'''<?php
        function inner($n) { global $$n; $$n=5; unset($GLOBALS[$n]);
            var_dump($$n,isset($GLOBALS[$n])); }
        function outer($n) { $$n=9; inner($n); var_dump($$n); }
        outer('a b'); var_dump(isset(${'a b'}));''')
    compare_source('generator retains a dynamic alias across suspension', b'''<?php
        function gen($n,&$x) { $$n=&$x; yield $$n; yield $$n; }
        $a=1; foreach(gen('a b',$a) as $v) { echo $v; $a++; }''')
    compare_source('string conversion runs on both legs of coalescing assignment', b'''<?php
        class Key {function __toString(){echo 'call';return 'a';}}
        $k=new Key; $$k ??= 4; $$k ??= 5; var_dump($a);''')
    compare_source('recursive forward call with isolated locals', b'''<?php
        $n = 99; var_dump(FACT(6), $n);
        function fact($n) { if ($n <= 1) return 1; return $n * fact($n - 1); }''')
    compare_source('capture earlier arguments before mutation', b'''<?php
        function pair($x, $y) { return [$x, $y]; }
        function bump(&$x) { $x++; return $x; }
        $a = 1; var_dump(pair($a, bump($a)), $a);''')
    compare_source('all arguments run before dump output', b'''<?php
        function bump(&$x) { echo $x; $x++; return $x; }
        $a = 4; var_dump($a, bump($a), $a);''')
    compare_source('reference return survives frame teardown', b'''<?php
        function &first(&$a) { return $a[0]; }
        $a = [4]; $copy = first($a); $alias =& first($a); $alias++;
        var_dump($a, $copy, $alias);''')
    compare_source('return in nested loops unwinds local aliases', b'''<?php
        function find($a, $limit = 4) {
            foreach ($a as &$x) { while ($x > 0) { if ($x < $limit) return $x; $x--; } }
        }
        $a = [0, 7]; var_dump(find($a), find([]), $a);''')
    compare_source('for step after continue and innermost break', b'''<?php
        $sum = 0; $a = [3, 4, 5, 6, 7];
        for ($i = 0; $i < count($a); $i++) {
            if ($i % 2 == 0) continue;
            for ($j = 3; $j > 0; $j--) { if ($j === 1) break; $sum += $a[$i] * $j; }
        }
        var_dump($sum, $i, $j);''')
    compare_source('while and do check at different times', b'''<?php
        $i = 3; while ($i < 3) echo 0;
        do { $i--; if ($i == 1) continue; echo $i; } while ($i > 0);
        while ($i < 4) { $i += 2; echo $i; }''')
    compare_source('numbered jumps release inner iterators', b'''<?php
        $a = [2, 3]; for ($i = 0; $i < 4; ++$i) {
            foreach ($a as $v) { if ($i < 2) continue 2; echo $v; break 2; }
            echo 9;
        }
        while ($i++ < 4) echo $i; var_dump($i, $a);''')
    compare_source('short circuit skips side effects', b'''<?php
        function mark(&$x) { $x++; return true; }
        $x = 0; if (false && mark($x) || true || mark($x)) echo $x;
        if (!mark($x)) echo 9; elseif ($x === 1) echo 1; else echo 2;''')
    compare_source('PHP truthiness including string zero', b'''<?php
        foreach ([false, true, null, 0, -1, 0.0, '', '0', '00', [], [0]] as $i => $v) {
            if ($v) echo $i, ':'; else echo '-';
        }''')
    compare_source('by-value iteration reads the original table', b'''<?php
        $a = [3, 4, 5]; foreach ($a as $k => $v) {
            if ($k === 0) { unset($a[1]); $a[] = 9; } echo $v;
        } var_dump($a);''')
    compare_source('live by-reference iteration separates the copy', b'''<?php
        $a = [1, 2]; $b = $a;
        foreach ($a as $k => &$v) { if ($k === 0) $a[] = 3; $v += 10; }
        $v = 42; var_dump($a, $b);''')

    compare_source('literal evaluation before reassignment', b'''<?php
        $a = [7]; $a = ["old" => $a, 5 => [$a[0], 2]]; var_dump($a);''')
    compare_source('spread renumbers only integer keys', b'''<?php
        $n = 7; $a = [5 => &$n, 's' => 'old', 9 => 4];
        $b = [2 => 1, ...$a, 's' => 'new']; $n = 8; var_dump($a, $b);''')
    compare_source('union preserves keys and left values', b'''<?php
        $a = [3 => 7, 's' => 2] + [3 => 5, 1 => 4, 's' => 3]; var_dump($a);''')
    compare_source('identity checks order, types and nesting', b'''<?php
        var_dump([1, 2] === [1 => 2, 0 => 1], [1] !== ['1'], [[1]] === [[1]]);''')
    compare_source('copy reads before nested destination exists', b'''<?php
        $a = [[1]]; $a[0][] = $a; var_dump($a);''')
    compare_source('duplicate keys replace rather than mutate references', b'''<?php
        $n = 42; $a = ['x' => &$n, 'x' => 3]; $b = ['x' => &$n, ...$a];
        var_dump($n, $a, $b);''')
    compare_source('integer addition before identity', b'''<?php
        var_dump(2 + 3 + 4 === 9, (7 + -2) !== '5', -0.0 === 0.0);''')
    compare_source('nested functions skip deleted keys', b'''<?php
        $a = ['x' => 1, 7 => 2, 'y' => 3]; unset($a[7]);
        var_dump(array_reverse(array_keys($a)), array_values($a) === [1,3]);''')
    compare_source('negative byte offset', b'''<?php
        $x = hex2bin('ff0061'); var_dump($x[-3], $x[-2], $x[-1]);''')

    compare_source('named alias', b'''<?php
        $basket = [7]; // Copies keep an active reference.
        $alias = &$basket[0]; $copy = $basket;
        $copy[0] = 123; var_dump($basket[0], $copy[0]);''')
    compare_source('recursive display', b'<?php $a=[]; $a[]=&$a; var_dump($a); print_r($a);')
    compare_source('lingering loop alias', b'''<?php
        $items = ['first', 'second', 'third'];
        foreach ($items as &$item) {}
        foreach ($items as $item) {}
        var_dump($items);''')
    compare_source('binary and nested arrays', b'''<?php
        $a = array(); $a['key'][2] = hex2bin('6100ff');
        print_r($a); var_dump($a);''')
    for hint in ['int|INT', 'false|true', '(B&A)|(A&B)', 'A|(A&B)', 'mixed|int', 'iterable&Iterator', '?int|float', '?A&B']:
        source = f'<?php $a = [1]; var_dump($a);\nfunction f({hint} $x) {{}}'.encode()
        reference = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
        actual = run(['./php_blood', '--php'], source)
        if reference[:2] != (255, b'') or actual != reference:
            raise SystemExit(f'{hint} must fail before execution: {reference!r} vs {actual!r}')
    for suffix in [b'unsupported();', b'$a = [', b"$a = 'unterminated",
                   b'function g() { yield from ; }',
                   b'if (false) { unknown(); }', b'if (true) { function f($x) {} } else { function f(&$x) {} } $v=3; f($v);',
                   b'function f() {} function F() {}']:
        source = b'<?php $a = [1]; var_dump($a);\n' + suffix
        status, output, error = run(['./php_blood', '--php'], source)
        if (status, output, error) != (2, b'', b'Unsupported PHP syntax on line 2\n'):
            raise SystemExit(f'Expected rejection before execution: {status}, {output!r}, {error!r}')
    for path in ['README.md', 'file:///example', 'https://example.invalid', 'php://stdin']:
        source = f'<?php var_dump(file_get_contents("{path}"));'.encode()
        if run(['./php_blood', '--php'], source) != (2, b'', b'Unsupported PHP operands on line 1\n'):
            raise SystemExit(f'Expected rejection of external stream: {path}')
    for source in [b'<?php for (;;) {}', b'<?php function f() { f(); } f();']:
        actual = run(['./php_blood', '--php'], source)
        if actual != (2, b'', b'Prototype execution limit on line 1\n'):
            raise SystemExit(f'Expected bounded execution: {actual!r}')
