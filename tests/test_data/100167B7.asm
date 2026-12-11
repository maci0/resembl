; ---- 100167B7 ----
?_2527:
    push eax
    lea eax, [esp+1CH]
    lea ecx, [esp+18H]
    push eax
    lea edx, [esp+18H]
    push ecx
    push edx
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2528
    push 1
    push ?_5421
    push 3256
    jmp ?_2525
