; ---- 1001BA71 ----
?_3352:
    mov eax, dword [?_5575]
    cmp eax, 1
    jz ?_3353
    test eax, eax
    jnz ?_3354
    cmp dword [?_5576], 1
    jnz ?_3354
?_3353: call ?_4160
?_3354: push dword [esp+4H]
    call ?_4164
    push 255
    call near [?_5445]
    pop ecx
    pop ecx
    ret
