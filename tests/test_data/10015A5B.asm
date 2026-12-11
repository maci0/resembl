; ---- 10015A5B ----
?_2395:
    mov ebx, dword [esp+218H]
    push ?_5409
    push ebx
    lea edx, [esp+1CH]
    push ?_5408
    push edx
    call ?_3039
    lea eax, [esp+24H]
    push ?_5182
    push eax
    call ?_3038
    mov esi, eax
    add esp, 24
    test esi, esi
    jnz ?_2396
    push 1
    push ?_5407
    push 1269
    push ?_5397
    call ?_0267
    add esp, 16
    mov eax, 4294967293
    pop edi
    pop esi
    pop ebx
    add esp, 520
    ret
