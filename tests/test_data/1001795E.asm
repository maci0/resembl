; ---- 1001795E ----
?_2689:
    cmp byte [edi], 4
    jnz ?_2690
    mov edx, dword [esi+5DH]
    push 84
    push 0
    push 1
    push edx
    call ?_2482
    add esp, 16
    pop edi
    pop esi
    ret
