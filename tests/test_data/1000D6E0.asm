; ---- 1000D6E0 ----
?_1488:
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+14H]
    mov edx, dword [eax+10H]
    push ecx
    push edx
    call ?_2824
    add esp, 8
    test eax, eax
    push 1
    jl ?_1489
    push ?_5286
    push 10653
    push ?_5260
    call ?_0267
    add esp, 16
    xor eax, eax
    ret
