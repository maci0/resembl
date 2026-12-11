; ---- 10015B28 ----
?_2398:
    push ?_5404
    mov ecx, 343174
    xor eax, eax
    push ebx
    lea edx, [esp+1CH]
    push ?_5408
    rep stosd
    push edx
    call ?_3039
    lea eax, [esp+24H]
    push ?_5182
    push eax
    call ?_3038
    mov esi, eax
    add esp, 24
    test esi, esi
    jnz ?_2399
    push 1
    push ?_5403
    push 1325
    push ?_5397
    call ?_0267
    add esp, 16
    mov eax, 4294967290
    pop edi
    pop esi
    pop ebx
    add esp, 520
    ret
