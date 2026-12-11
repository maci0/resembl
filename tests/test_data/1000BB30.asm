; ---- 1000BB30 ----
?_1254:
    push edi
    push 1
    lea ecx, [esp+18H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1255
    push 1
    push ?_5245
    push 3699
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
