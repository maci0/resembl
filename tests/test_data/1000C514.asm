; ---- 1000C514 ----
?_1314:
    push edi
    push 1
    lea edx, [esp+1CH]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1315
    pop edi
    pop esi
    pop ebx
    add esp, 60
    ret
