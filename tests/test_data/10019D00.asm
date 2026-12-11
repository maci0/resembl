; ---- 10019D00 ----
?_2980:
    mov eax, dword [esp+4H]
    cmp word [eax], 477
    mov eax, dword [eax+0EH]
    jnz ?_2981
    add eax, 2
    lea eax, [eax+eax*4]
    ret
