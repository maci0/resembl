; ---- 10016D07 ----
?_2566:
    mov edi, dword [esp+218H]
    lea eax, [esp+10H]
    push edi
    lea ecx, [esp+0CH]
    push eax
    lea edx, [esp+14H]
    push ecx
    push edx
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2567
    mov eax, dword [esp+220H]
    lea ecx, [esp+14H]
    push eax
    push esi
    push ?_5423
    push ecx
    call ?_3039
    lea edx, [esp+24H]
    push 8
    push edx
    push 3581
    push ?_5397
    call ?_0267
    add esp, 32
    xor eax, eax
    pop edi
    pop esi
    add esp, 524
    ret
