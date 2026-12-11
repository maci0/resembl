; ---- 1000C4F7 ----
?_1313:
    push edi
    push 1
    lea ecx, [esp+18H]
    push 4
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_1314
    pop edi
    pop esi
    pop ebx
    add esp, 60
    ret
