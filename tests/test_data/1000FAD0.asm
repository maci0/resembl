; ---- 1000FAD0 ----
?_1787:
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+10H]
    push ecx
    call ?_2414
    add esp, 4
    test eax, eax
    jnz ?_1788
    push 1
    push ?_5330
    push 21208
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    ret
