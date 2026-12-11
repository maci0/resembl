; ---- 10002632 ----
?_0153:
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_0154: sub esp, 264
    push ebx
    mov bl, byte [esp+114H]
    push ebp
    mov ebp, dword [esp+114H]
    test bl, 01H
    push esi
    je ?_0159
    mov edx, dword [esp+120H]
    xor eax, eax
    mov ecx, ?_5059
?_0155: cmp edx, dword [ecx]
    jz ?_0156
    add ecx, 4
    inc eax
    cmp ecx, ?_5060
    jl ?_0155
    jmp ?_0157
?_0156: shl eax, 5
    add eax, ?_5060
    push eax
    push ?_5789
    lea eax, [esp+18H]
    push ?_5064
    push eax
    call ?_3039
    lea ecx, [esp+20H]
    push ?_5063
    push ecx
    call ?_3038
    mov esi, eax
    add esp, 24
    test esi, esi
    jnz ?_0158
?_0157: push ?_5062
    push ?_5789
    lea edx, [esp+18H]
    push ?_5064
    push edx
    call ?_3039
    lea eax, [esp+20H]
    push ?_5063
    push eax
    call ?_3038
    mov esi, eax
    add esp, 24
    test esi, esi
    jz ?_0159
?_0158: push esi
    push ebp
    call ?_3035
    push esi
    push ?_5061
    call ?_3035
    push esi
    call ?_3029
    add esp, 20
?_0159: test bl, 04H
    jz ?_0160
    mov esi, dword [imp_OutputDebugStringA]
    push ebp
    call esi
    push ?_5061
    call esi
?_0160: test bl, 08H
    jz ?_0161
    push edi
    lea ecx, [esp+10H]
    push 0
    push ecx
    mov edi, ebp
    or ecx, 0FFFFFFFFH
    xor eax, eax
    mov edx, dword [?_5790]
    repne scasb
    mov esi, dword [imp_WriteConsoleA]
    not ecx
    dec ecx
    push ecx
    push ebp
    push edx
    call esi
    mov ecx, dword [?_5790]
    lea eax, [esp+10H]
    push 0
    push eax
    push 1
    push ?_5061
    push ecx
    call esi
    pop edi
?_0161: pop esi
    pop ebp
    pop ebx
    add esp, 264
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
