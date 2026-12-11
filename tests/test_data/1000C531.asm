; ---- 1000C531 ----
?_1315:
    push edi
    push 1
    lea eax, [esp+1DH]
    push 1
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1316
    pop edi
    pop esi
    pop ebx
    add esp, 60
    ret
