; ---- 10009D30 ----
?_1037:
    sub esp, 1284
    push ebx
    push esi
    push edi
    call near [imp_GetCurrentThread]
    push 2
    push eax
    call near [imp_SetThreadPriority]
    push 3
    push 0
    push 0
    push ?_1047
    call ?_0248
    push 32678
    call ?_0668
    mov edi, ?_5198
    or ecx, 0FFFFFFFFH
    xor eax, eax
    lea edx, [esp+20H]
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    lea edx, [esp+20H]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    xor eax, eax
    and ecx, 03H
    rep movsb
    mov edi, ?_5221
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    mov esi, edi
    mov ebx, ecx
    mov edi, edx
    or ecx, 0FFFFFFFFH
    repne scasb
    mov ecx, ebx
    dec edi
    shr ecx, 2
    rep movsd
    mov ecx, ebx
    lea eax, [esp+20H]
    and ecx, 03H
    push eax
    rep movsb
    call ?_2392
    add esp, 24
    test eax, eax
    pop edi
    pop esi
    pop ebx
    jge ?_1038
    lea ecx, [esp]
    lea edx, [esp+104H]
    push ecx
    push ?_5220
    push edx
    call ?_3039
    lea eax, [esp+110H]
    push 1
    push eax
    push 973
    push ?_5209
    call ?_0267
    add esp, 28
    add esp, 1284
    ret
