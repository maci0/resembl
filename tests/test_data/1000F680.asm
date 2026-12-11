; ---- 1000F680 ----
?_1750:
    mov eax, dword [esp+4H]
    push esi
    mov ecx, dword [eax+10H]
    push ecx
    push 1
    push 1
    call ?_2609
    mov esi, eax
    add esp, 12
    test esi, esi
    jnz ?_1751
    push 1
    push ?_5325
    push 19506
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    ret
