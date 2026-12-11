; ---- 10022F51 ----
?_4774:
    push dword [?_5791]
    push dword [ebp+10H]
    push dword [ebp+0CH]
    push dword [ebp+10H]
    push dword [ebp+8H]
    push 1
    push dword [?_5797]
    call ?_4812
    add esp, 28
    test eax, eax
    jnz ?_4775
    mov eax, 2147483647
    pop ebp
    ret
