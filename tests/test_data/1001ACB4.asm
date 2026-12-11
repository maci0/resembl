; ---- 1001ACB4 ----
?_3172:
    test byte [esi+0DH], 40H
    jz ?_3173
    push dword [esi+10H]
    call ?_3989
    neg eax
    pop ecx
    pop esi
    sbb eax, eax
    ret
