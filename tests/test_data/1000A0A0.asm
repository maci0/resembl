; ---- 1000A0A0 ----
?_1051:
    xor ebp, ebp
    mov eax, ?_5761
?_1052: cmp dword [eax], 0
    jz ?_1053
    add eax, 2507364
    inc ebp
    cmp eax, ?_5770
    jge ?_1054
    jmp ?_1052
?_1053: mov eax, ebp
    shl eax, 4
    add eax, ebp
    shl eax, 8
    add eax, ebp
    shl eax, 4
    add eax, ebp
    lea eax, [eax+eax*8]
    lea esi, [?_5761+eax*4]
    test esi, esi
    jnz ?_1055
?_1054: push 1
    push ?_5223
    push 1173
    push ?_5209
    call ?_0267
    mov eax, dword [?_5770]
    add esp, 16
    test eax, eax
    jnz ?_1056
    mov esi, ?_5770
?_1055: mov eax, dword [?_5759]
    lea ecx, [esp+10H]
    lea edx, [esp+14H]
    push ecx
    push edx
    push eax
    mov dword [esp+1CH], 16
    call near [imp_WS2_32_Ordinal_1]
    mov ebx, eax
    cmp ebx, -1
    jnz ?_1057
?_1056: pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 280
    ret
