; ---- 10016DE0 ----
?_2572:
    mov eax, dword [esp+4H]
    sub esp, 8
    lea ecx, [esp+4H]
    lea edx, [esp+0CH]
    push esi
    push edi
    push eax
    push ecx
    lea eax, [esp+10H]
    push edx
    push eax
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2574
    push 1
    push ?_5425
    push 3629
    push ?_5397
    call ?_0267
    add esp, 16
?_2573: pop edi
    xor eax, eax
    pop esi
    add esp, 8
    ret
