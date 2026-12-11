; ---- 10009E60 ----
?_1040:
    sub esp, 420
    mov eax, ?_5763
?_1041: mov dword [eax-14H], 0
    mov dword [eax], -1
    add eax, 2507364
    cmp eax, ?_5772
    jl ?_1041
    push esi
    lea eax, [esp+18H]
    push edi
    push eax
    push 257
    call near [imp_WS2_32_Ordinal_115]
    push 6
    push 1
    push 2
    call near [imp_WS2_32_Ordinal_23]
    mov esi, eax
    cmp esi, -1
    je ?_1045
    mov edi, dword [imp_WS2_32_Ordinal_21]
    lea ecx, [esp+8H]
    push 4
    push ecx
    push 4
    push 65535
    push esi
    mov dword [esp+1CH], 1
    call edi
    cmp eax, -1
    je ?_1044
    lea edx, [esp+8H]
    push 4
    push edx
    push -129
    push 65535
    push esi
    mov dword [esp+1CH], 1
    call edi
    cmp eax, -1
    je ?_1044
    lea eax, [esp+8H]
    push 4
    push eax
    push 4098
    push 65535
    push esi
    mov dword [esp+1CH], 131072
    call edi
    cmp eax, -1
    jnz ?_1042
    push 1
    push ?_5178
    push 1060
    push ?_5209
    call ?_0267
    add esp, 16
    jmp ?_1044
?_1042: lea ecx, [esp+8H]
    push 4
    push ecx
    push 4097
    push 65535
    push esi
    mov dword [esp+1CH], 131072
    call edi
    cmp eax, -1
    jnz ?_1043
    push 1
    push ?_5177
    push 1067
    push ?_5209
    call ?_0267
    add esp, 16
    jmp ?_1044
?_1043: lea edx, [esp+8H]
    mov dword [esp+8H], 1
    push edx
    push -2147195266
    push esi
    call near [imp_WS2_32_Ordinal_10]
    cmp eax, -1
    jz ?_1044
    mov eax, dword [esp+1B0H]
    mov word [esp+0CH], 2
    push eax
    mov dword [esp+14H], 0
    call near [imp_WS2_32_Ordinal_9]
    lea ecx, [esp+0CH]
    push 16
    push ecx
    push esi
    mov word [esp+1AH], ax
    call near [imp_WS2_32_Ordinal_2]
    cmp eax, -1
    jz ?_1044
    push 5
    push esi
    call near [imp_WS2_32_Ordinal_13]
    cmp eax, -1
    jnz ?_1046
?_1044: push 2
    push esi
    call near [imp_WS2_32_Ordinal_22]
    push esi
    call near [imp_WS2_32_Ordinal_3]
?_1045: call near [imp_WS2_32_Ordinal_116]
    pop edi
    or eax, 0FFFFFFFFH
    pop esi
    add esp, 420
    ret
